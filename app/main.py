from pathlib import Path

from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from app.parser.portfolio_parser import (
    parse_portfolio
)

from app.services.market_data import (
    get_all_holdings,
    weight_by_exposure,
    group_by_sector
)
from app.services.llm import analyze_with_llm
from app.types import AnalyzeResponse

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
        holdings = get_all_holdings(portfolio) # sale una lista de dicts (holdings)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"No se pudo obtener datos de mercado: {e}")

    weighted = weight_by_exposure(holdings)
    sectors  = group_by_sector(weighted)

    if not sectors:
        raise HTTPException(
            status_code=502,
            detail="No se pudo obtener holdings para ningún ETF del portfolio.",
        )

    analysis = await run_in_threadpool(analyze_with_llm, sectors)

    return {"sectors": sectors, "analysis": analysis}


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")