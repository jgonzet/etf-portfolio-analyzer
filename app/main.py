from fastapi import FastAPI, UploadFile, File

from app.parser.portfolio_parser import (
    parse_portfolio
)

from app.services.market_data import (
    get_ticker_info
)

app = FastAPI()


@app.get("/")
def root():
    return {"status": "ok"}


@app.post("/upload")
async def upload_csv(file: UploadFile = File(...)):
    return parse_portfolio(file.file)

@app.get("/ticker/{ticker}")
def ticker_info(ticker: str):
    return get_ticker_info(ticker)