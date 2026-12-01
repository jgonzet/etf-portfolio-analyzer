import logging
import os
from pathlib import Path
from typing import Annotated, cast

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from starlette.types import Scope

from app.parser.portfolio_parser import (
    parse_portfolio
)

from app.metrics import build_context, run_all
from app.narration import run_narrations
from app.services.runs_log import log_run
from app.types import DEFAULT_LANGUAGE, AnalyzeError, AnalyzeResponse, DataIssue, DataStatus, Language, LLMAnalysis

logger = logging.getLogger(__name__)

STATIC_DIR = Path(__file__).parent / "static"
# Browsers revalidate the frontend on every load (a cheap 304 when unchanged), so
# an updated JS/CSS file is never mixed with a stale cached one.
NO_CACHE_HEADERS = {"Cache-Control": "no-cache"}


class NoCacheStaticFiles(StaticFiles):
    """StaticFiles that tells the browser to revalidate every file before reusing it."""

    def file_response(
        self,
        full_path: str | os.PathLike[str],
        stat_result: os.stat_result,
        scope: Scope,
        status_code: int = 200,
    ) -> Response:
        response = super().file_response(full_path, stat_result, scope, status_code)
        response.headers.update(NO_CACHE_HEADERS)
        return response

app = FastAPI()


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html", headers=NO_CACHE_HEADERS)


@app.post("/analyze")
async def analyze_portfolio(
    file: UploadFile = File(...),
    language: Annotated[Language, Form()] = DEFAULT_LANGUAGE,
) -> AnalyzeResponse:
    """Analyzes an uploaded portfolio CSV; `language` is the narrations' language."""
    portfolio = parse_portfolio(file.file)

    try:
        ctx = await run_in_threadpool(build_context, portfolio)
    except Exception:
        logger.exception("build_context failed")
        error: AnalyzeError = {"code": "market_data_failed", "message": "Could not fetch market data."}
        raise HTTPException(status_code=502, detail=error)

    if not ctx["holdings"]:
        error = {
            "code": "no_holdings",
            "message": "Could not fetch holdings for any ETF in the portfolio.",
            "data_status": _data_status(ctx["issues"]),
            "issues": ctx["issues"],
        }
        raise HTTPException(status_code=502, detail=error)

    enriched, metrics_status = run_all(ctx)

    narration = await run_in_threadpool(run_narrations, enriched, language)
    await run_in_threadpool(log_run, narration, "analyze", file.filename)

    return cast(
        AnalyzeResponse,
        {
            **enriched,
            "data_status": _data_status(ctx["issues"]),
            "issues": ctx["issues"],
            "metrics_status": metrics_status,
            "narration": _without_prompts(narration),
        },
    )


def _data_status(issues: list[DataIssue]) -> DataStatus:
    """`ok` when nothing degraded the data, `degraded` as soon as there is an issue."""
    return "degraded" if issues else "ok"


def _without_prompts(narration: dict[str, LLMAnalysis]) -> dict[str, LLMAnalysis]:
    """Drops each narration's `prompt`: it belongs in the runs log, not in the response."""
    return {
        insight: cast(LLMAnalysis, {k: v for k, v in analysis.items() if k != "prompt"})
        for insight, analysis in narration.items()
    }


app.mount("/static", NoCacheStaticFiles(directory=STATIC_DIR), name="static")