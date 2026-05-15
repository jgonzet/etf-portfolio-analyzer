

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
):
    portfolio = parse_portfolio(file.file)
    holdings  = get_all_holdings(portfolio)
    weighted  = weight_by_exposure(holdings)
    sectors   = group_by_sector(weighted)
    
    # analysis  = analyze_with_llm(sectors)         # por hacer

    
    return sectors

@app.get("/testing_holdings/{etf}")
def caca(etf: str):
    return get_etf_holdings(etf)