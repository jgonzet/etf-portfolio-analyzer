import asyncio
import io
import json
from pathlib import Path
from typing import Any

import pytest
from fastapi import HTTPException, UploadFile

import app.main as main
from app.types import DataIssue, LLMAnalysis

# These call the endpoint function directly instead of going through an HTTP
# client: the real response is validated against `AnalyzeResponse`, which
# would need fake data for every insight just to test the wiring around the
# narration step. scripts/smoke_test.py covers the full HTTP path.

CSV = b"ticker,quantity\nVOO,1\n"
NARRATION: dict[str, LLMAnalysis] = {
    "overlap": {"summary": "fine", "available": True, "prompt": "the overlap prompt"},
    "valuation": {"summary": "nothing", "available": False, "error": "no_data"},
}
NARRATION_WITHOUT_PROMPTS: dict[str, LLMAnalysis] = {
    "overlap": {"summary": "fine", "available": True},
    "valuation": {"summary": "nothing", "available": False, "error": "no_data"},
}


def upload(content: bytes = CSV, name: str = "portfolio.csv") -> UploadFile:
    return UploadFile(file=io.BytesIO(content), filename=name)


@pytest.fixture
def fake_pipeline(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(main, "build_context", lambda portfolio: {"holdings": [{}], "issues": []})
    monkeypatch.setattr(main, "run_all", lambda ctx: ({}, {}))
    monkeypatch.setattr(main, "run_narrations", lambda enriched, language: NARRATION)


def test_analyze_returns_the_narration_without_prompts_and_logs_the_run_with_them(
    fake_pipeline: None, isolated_runs_log: Path
) -> None:
    response: Any = asyncio.run(main.analyze_portfolio(upload()))

    assert response["narration"] == NARRATION_WITHOUT_PROMPTS
    assert NARRATION["overlap"]["prompt"] == "the overlap prompt"  # the shared dict is left intact

    (line,) = isolated_runs_log.read_text(encoding="utf-8").splitlines()
    record = json.loads(line)
    assert record["source"] == "analyze"
    assert record["input"] == "portfolio.csv"
    assert [pair["insight"] for pair in record["pairs"]] == ["overlap", "valuation"]
    assert record["pairs"][0]["prompt"] == "the overlap prompt"
    assert record["pairs"][1]["error"] == "no_data"


def test_analyze_still_responds_when_the_runs_log_cannot_be_written(
    fake_pipeline: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    blocker = tmp_path / "a_file"
    blocker.write_text("not a directory")
    monkeypatch.setenv("RUNS_LOG_PATH", str(blocker / "runs.jsonl"))

    response: Any = asyncio.run(main.analyze_portfolio(upload()))

    assert response["narration"] == NARRATION_WITHOUT_PROMPTS


def test_analyze_logs_nothing_for_a_rejected_upload(fake_pipeline: None, isolated_runs_log: Path) -> None:
    with pytest.raises(HTTPException) as excinfo:
        asyncio.run(main.analyze_portfolio(upload(b"foo,bar\n1,2\n")))

    assert excinfo.value.status_code == 400
    assert not isolated_runs_log.exists()


def test_analyze_logs_nothing_when_no_etf_has_holdings(monkeypatch: pytest.MonkeyPatch, isolated_runs_log: Path) -> None:
    monkeypatch.setattr(main, "build_context", lambda portfolio: {"holdings": [], "issues": []})

    with pytest.raises(HTTPException) as excinfo:
        asyncio.run(main.analyze_portfolio(upload()))

    assert excinfo.value.status_code == 502
    assert not isolated_runs_log.exists()


def test_analyze_logs_nothing_when_building_the_context_fails(
    monkeypatch: pytest.MonkeyPatch, isolated_runs_log: Path
) -> None:
    def boom(portfolio: object) -> None:
        raise RuntimeError("yfinance down")

    monkeypatch.setattr(main, "build_context", boom)

    with pytest.raises(HTTPException) as excinfo:
        asyncio.run(main.analyze_portfolio(upload()))

    assert excinfo.value.status_code == 502
    assert not isolated_runs_log.exists()


def test_analyze_reports_ok_when_there_are_no_issues(fake_pipeline: None, isolated_runs_log: Path) -> None:
    response: Any = asyncio.run(main.analyze_portfolio(upload()))

    assert response["data_status"] == "ok"
    assert response["issues"] == []


def test_analyze_reports_degraded_and_the_issues_when_there_are_some(
    monkeypatch: pytest.MonkeyPatch, isolated_runs_log: Path
) -> None:
    issues: list[DataIssue] = [
        {"code": "etf_excluded", "etf": "BAD", "reason": "not_found"},
        {"code": "stale_cache", "etf": "VOO", "dataset": "holdings", "age_days": 4},
    ]
    monkeypatch.setattr(main, "build_context", lambda portfolio: {"holdings": [{}], "issues": issues})
    monkeypatch.setattr(main, "run_all", lambda ctx: ({}, {}))
    monkeypatch.setattr(main, "run_narrations", lambda enriched, language: NARRATION)

    response: Any = asyncio.run(main.analyze_portfolio(upload()))

    assert response["data_status"] == "degraded"
    assert response["issues"] == issues


def test_analyze_502_carries_the_issues_when_no_etf_has_holdings(
    monkeypatch: pytest.MonkeyPatch, isolated_runs_log: Path
) -> None:
    issues: list[DataIssue] = [{"code": "etf_excluded", "etf": "VOO", "reason": "fetch_error"}]
    monkeypatch.setattr(main, "build_context", lambda portfolio: {"holdings": [], "issues": issues})

    with pytest.raises(HTTPException) as excinfo:
        asyncio.run(main.analyze_portfolio(upload()))

    detail: Any = excinfo.value.detail
    assert detail["code"] == "no_holdings"
    assert detail["data_status"] == "degraded"
    assert detail["issues"] == issues


def test_analyze_502_for_an_unexpected_failure_does_not_expose_the_exception_text(
    monkeypatch: pytest.MonkeyPatch, isolated_runs_log: Path
) -> None:
    def boom(portfolio: object) -> None:
        raise RuntimeError("secret internal detail")

    monkeypatch.setattr(main, "build_context", boom)

    with pytest.raises(HTTPException) as excinfo:
        asyncio.run(main.analyze_portfolio(upload()))

    detail: Any = excinfo.value.detail
    assert detail["code"] == "market_data_failed"
    assert "secret internal detail" not in str(detail)
    assert "issues" not in detail
