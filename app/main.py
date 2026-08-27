from fastapi import FastAPI, UploadFile, File

from app.parser.portfolio_parser import (
    parse_portfolio
)

from app.services.market_data import (
    get_ticker_info,
    get_etf_holdings,
    get_all_holdings,
    weight_by_exposure,
    group_by_sector
)
from app.services.llm import analyze_with_llm
from app.types import AnalyzeResponse

app = FastAPI()

@app.get("/")
def root():
    return {"status": "ok"}


# voy a levantar un archivo y parsearlo, para obtener el pf en forma de dict
@app.post("/upload")
async def upload_csv(file: UploadFile = File(...)):
    return parse_portfolio(file.file)


@app.get("/ticker/{ticker}")
def ticker_info(ticker: str):
    return get_ticker_info(ticker)


@app.get("/holdings/{ticker}")
def etf_holdings(ticker: str):
    return get_etf_holdings(ticker)


@app.post("/analyze")
async def analyze_portfolio(
    file: UploadFile = File(...)
) -> AnalyzeResponse:
    portfolio = parse_portfolio(file.file)
    holdings  = get_all_holdings(portfolio) # sale una lista de dicts (holdings)
    weighted  = weight_by_exposure(holdings)
    sectors   = group_by_sector(weighted)
    analysis  = analyze_with_llm(sectors)

    return {"sectors": sectors, "analysis": analysis}