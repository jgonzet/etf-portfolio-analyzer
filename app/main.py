from pathlib import Path
from typing import cast

from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from app.parser.portfolio_parser import (
    parse_portfolio
)

from app.metrics import build_context, run_all
from app.narration import run_narrations
from app.services.runs_log import log_run
from app.types import AnalyzeResponse, LLMAnalysis

STATIC_DIR = Path(__file__).parent / "static"

app = FastAPI()


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.post("/analyze")
async def analyze_portfolio(
    file: UploadFile = File(...)
) -> AnalyzeResponse:
    
    portfolio = parse_portfolio(file.file)

    try:
        ctx = build_context(portfolio)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"No se pudo obtener datos de mercado: {e}")

    if not ctx["holdings"]:
        raise HTTPException(
            status_code=502,
            detail="No se pudo obtener holdings para ningún ETF del portfolio.",
        )

    enriched, metrics_status = run_all(ctx)

    narration = await run_in_threadpool(run_narrations, enriched)
    await run_in_threadpool(log_run, narration, "analyze", file.filename)

    return cast(
        AnalyzeResponse,
        {
            **enriched,
            "excluded_etfs": ctx["excluded"],
            "metrics_status": metrics_status,
            "narration": _without_prompts(narration),
        },
    )


def _without_prompts(narration: dict[str, LLMAnalysis]) -> dict[str, LLMAnalysis]:
    """Drops each narration's `prompt`: it belongs in the runs log, not in the response."""
    return {
        insight: cast(LLMAnalysis, {k: v for k, v in analysis.items() if k != "prompt"})
        for insight, analysis in narration.items()
    }


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")