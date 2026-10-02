from typing import Any

import pytest

import app.narration.registry as registry
import app.services.llm as llm
from app.narration.registry import NO_DATA_ANALYSIS, register_narrator, run_narrations
from app.services.llm import generate_narration
from app.types import LLMAnalysis


class FakeClient:
    """Stands in for `ollama.Client`: returns `content` or raises `error`."""

    def __init__(self, content: str | None = None, error: Exception | None = None) -> None:
        self._content = content
        self._error = error

    def chat(self, **kwargs: Any) -> dict:
        if self._error is not None:
            raise self._error
        return {"message": {"content": self._content}}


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


def test_run_narrations_marks_a_raising_narrator_and_still_runs_the_others(empty_registry: None) -> None:
    def failing(enriched: dict) -> LLMAnalysis:
        raise ValueError("boom")

    ok: LLMAnalysis = {"summary": "fine", "available": True, "prompt": "p"}
    register_narrator("bad")(failing)
    register_narrator("good")(lambda enriched: ok)

    results = run_narrations({})

    assert results["bad"]["available"] is False
    assert results["bad"]["error"] == "narrator_error"
    assert "prompt" not in results["bad"]
    assert results["good"] == ok


def test_run_narrations_passes_through_no_data_and_logs_the_narrator_name(
    empty_registry: None, caplog: pytest.LogCaptureFixture
) -> None:
    register_narrator("empty_insight")(lambda enriched: NO_DATA_ANALYSIS)

    with caplog.at_level("WARNING"):
        results = run_narrations({})

    assert results["empty_insight"]["error"] == "no_data"
    assert "empty_insight" in caplog.text
    assert "no_data" in caplog.text
