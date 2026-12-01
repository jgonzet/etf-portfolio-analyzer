from typing import Any

import pytest

import app.narration.registry as registry
import app.services.llm as llm
from app.narration.registry import NO_DATA_ANALYSIS, register_narrator, run_narrations
from app.services.llm import generate_narration
from app.types import LLMAnalysis


class FakeClient:
    """Stands in for `ollama.Client`: returns `content` or raises `error`."""

    def __init__(
        self, content: str | None = None, error: Exception | None = None, prompt_eval_count: int | None = None
    ) -> None:
        self._content = content
        self._error = error
        self._prompt_eval_count = prompt_eval_count
        self.calls: list[dict[str, Any]] = []

    def chat(self, **kwargs: Any) -> dict:
        self.calls.append(kwargs)
        if self._error is not None:
            raise self._error
        return {"message": {"content": self._content}, "prompt_eval_count": self._prompt_eval_count}


def patch_client(monkeypatch: pytest.MonkeyPatch, client: FakeClient) -> None:
    monkeypatch.setattr(llm.ollama, "Client", lambda **kwargs: client)


@pytest.fixture
def empty_registry(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(registry, "_REGISTRY", {})


def test_generate_narration_success_carries_the_prompt(monkeypatch: pytest.MonkeyPatch) -> None:
    patch_client(monkeypatch, FakeClient(content="  all good  "))

    result = generate_narration("the prompt")

    assert result == {"summary": "all good", "available": True, "prompt": "the prompt"}


def test_generate_narration_llm_failure_is_llm_error_with_the_prompt(monkeypatch: pytest.MonkeyPatch) -> None:
    patch_client(monkeypatch, FakeClient(error=ConnectionError("down")))

    result = generate_narration("the prompt")

    assert result["available"] is False
    assert result["error"] == "llm_error"
    assert result["prompt"] == "the prompt"
    assert "down" not in result["summary"]  # exception message stays in the log only


@pytest.mark.parametrize("content", ["", "   ", None])
def test_generate_narration_empty_text_is_empty_response(monkeypatch: pytest.MonkeyPatch, content: str | None) -> None:
    patch_client(monkeypatch, FakeClient(content=content))

    result = generate_narration("the prompt")

    assert result["available"] is False
    assert result["error"] == "empty_response"
    assert result["prompt"] == "the prompt"


@pytest.fixture
def default_ctx_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OLLAMA_NUM_CTX", raising=False)
    monkeypatch.delenv("OLLAMA_MAX_NUM_CTX", raising=False)


@pytest.mark.parametrize(
    ("prompt_chars", "expected_num_ctx"),
    [
        (0, 4096),
        (2843, 4096),  # the largest narration prompt that never needed more
        (6144, 4096),  # exactly fills the base context with the answer reserve
        (6146, 6144),  # one character over: next step up
        (26554, 14336),  # every real holding flagged
        (30000, 16384),  # exactly the maximum
    ],
)
def test_generate_narration_sizes_num_ctx_to_the_prompt(
    monkeypatch: pytest.MonkeyPatch, default_ctx_env: None, prompt_chars: int, expected_num_ctx: int
) -> None:
    client = FakeClient(content="ok")
    patch_client(monkeypatch, client)

    result = generate_narration("x" * prompt_chars)

    assert result["available"] is True
    assert client.calls[0]["options"] == {"num_ctx": expected_num_ctx}


def test_generate_narration_prompt_beyond_the_maximum_is_not_sent(
    monkeypatch: pytest.MonkeyPatch, default_ctx_env: None
) -> None:
    client = FakeClient(content="ok")
    patch_client(monkeypatch, client)

    result = generate_narration("x" * 31000)

    assert result["available"] is False
    assert result["error"] == "prompt_too_long"
    assert result["prompt"] == "x" * 31000
    assert client.calls == []


def test_generate_narration_ctx_env_vars_override_the_defaults(
    monkeypatch: pytest.MonkeyPatch, default_ctx_env: None
) -> None:
    monkeypatch.setenv("OLLAMA_NUM_CTX", "8192")
    client = FakeClient(content="ok")
    patch_client(monkeypatch, client)
    generate_narration("short")
    assert client.calls[0]["options"] == {"num_ctx": 8192}

    monkeypatch.setenv("OLLAMA_MAX_NUM_CTX", "8192")
    assert generate_narration("x" * 26554)["error"] == "prompt_too_long"


def test_generate_narration_max_ctx_below_base_never_lowers_the_base(
    monkeypatch: pytest.MonkeyPatch, default_ctx_env: None
) -> None:
    monkeypatch.setenv("OLLAMA_NUM_CTX", "8192")
    monkeypatch.setenv("OLLAMA_MAX_NUM_CTX", "2048")
    client = FakeClient(content="ok")
    patch_client(monkeypatch, client)

    generate_narration("short")

    assert client.calls[0]["options"] == {"num_ctx": 8192}


@pytest.mark.parametrize("bad_value", ["abc", "-5", "0", ""])
def test_generate_narration_invalid_ctx_env_falls_back_to_the_default(
    monkeypatch: pytest.MonkeyPatch, default_ctx_env: None, bad_value: str
) -> None:
    monkeypatch.setenv("OLLAMA_NUM_CTX", bad_value)
    monkeypatch.setenv("OLLAMA_MAX_NUM_CTX", bad_value)
    client = FakeClient(content="ok")
    patch_client(monkeypatch, client)

    generate_narration("short")

    assert client.calls[0]["options"] == {"num_ctx": 4096}


def test_generate_narration_logs_when_ollama_reports_truncation(
    monkeypatch: pytest.MonkeyPatch, default_ctx_env: None, caplog: pytest.LogCaptureFixture
) -> None:
    patch_client(monkeypatch, FakeClient(content="ok", prompt_eval_count=4096))

    result = generate_narration("short")

    assert result["available"] is True  # the answer is still returned
    assert "truncated the prompt" in caplog.text


def test_generate_narration_does_not_log_truncation_when_the_prompt_fit(
    monkeypatch: pytest.MonkeyPatch, default_ctx_env: None, caplog: pytest.LogCaptureFixture
) -> None:
    patch_client(monkeypatch, FakeClient(content="ok", prompt_eval_count=300))

    generate_narration("short")

    assert "truncated" not in caplog.text


def test_run_narrations_marks_a_raising_narrator_and_still_runs_the_others(empty_registry: None) -> None:
    def failing(enriched: dict, language: str) -> LLMAnalysis:
        raise ValueError("boom")

    ok: LLMAnalysis = {"summary": "fine", "available": True, "prompt": "p"}
    register_narrator("bad")(failing)
    register_narrator("good")(lambda enriched, language: ok)

    results = run_narrations({}, "es")

    assert results["bad"]["available"] is False
    assert results["bad"]["error"] == "narrator_error"
    assert "prompt" not in results["bad"]
    assert results["good"] == ok


def test_run_narrations_passes_through_no_data_and_logs_the_narrator_name(
    empty_registry: None, caplog: pytest.LogCaptureFixture
) -> None:
    register_narrator("empty_insight")(lambda enriched, language: NO_DATA_ANALYSIS)

    with caplog.at_level("WARNING"):
        results = run_narrations({}, "es")

    assert results["empty_insight"]["error"] == "no_data"
    assert "empty_insight" in caplog.text
    assert "no_data" in caplog.text
