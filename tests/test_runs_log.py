import json
from pathlib import Path

import pytest

import app.services.runs_log as runs_log
from app.services.runs_log import log_run
from app.types import LLMAnalysis

OK: LLMAnalysis = {"summary": "fine", "available": True, "prompt": "the prompt"}
NO_DATA: LLMAnalysis = {"summary": "nothing", "available": False, "error": "no_data"}


@pytest.fixture
def log_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "nested" / "runs.jsonl"
    monkeypatch.setenv("RUNS_LOG_PATH", str(path))
    monkeypatch.setattr(runs_log, "_git_state", lambda: ("abc1234", False, None))
    return path


def test_log_run_appends_one_line_per_run_with_the_pairs(log_path: Path) -> None:
    log_run({"overlap": OK, "valuation": NO_DATA}, "analyze", "portfolio.csv")
    log_run({"overlap": OK}, "preview", "tests/fixtures/overlap_narration.py", "prompt v2")

    first, second = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines()]

    assert first["source"] == "analyze"
    assert first["input"] == "portfolio.csv"
    assert first["commit"] == "abc1234"
    assert first["dirty"] is False
    assert first["label"] is None
    assert first["pairs"] == [
        {"insight": "overlap", "prompt": "the prompt", "summary": "fine", "available": True, "error": None},
        {"insight": "valuation", "prompt": None, "summary": "nothing", "available": False, "error": "no_data"},
    ]
    assert second["source"] == "preview"
    assert second["label"] == "prompt v2"
    assert len(second["pairs"]) == 1


def test_log_run_keeps_non_ascii_text_readable(log_path: Path) -> None:
    log_run({"overlap": {"summary": "análisis", "available": True, "prompt": "ñ"}}, "analyze")

    assert "análisis" in log_path.read_text(encoding="utf-8")


def test_log_run_never_raises_when_the_path_is_unwritable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    blocker = tmp_path / "a_file"
    blocker.write_text("not a directory")
    monkeypatch.setenv("RUNS_LOG_PATH", str(blocker / "runs.jsonl"))
    monkeypatch.setattr(runs_log, "_git_state", lambda: (None, None, None))

    with caplog.at_level("WARNING"):
        log_run({"overlap": OK}, "analyze")

    assert "Could not write the runs log" in caplog.text


def test_git_state_is_all_none_when_git_is_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    def no_git(*args: str, **kwargs: object) -> None:
        raise FileNotFoundError("git")

    monkeypatch.setattr(runs_log.subprocess, "run", no_git)

    assert runs_log._git_state() == (None, None, None)
