from fastapi import FastAPI, UploadFile, File

from app.parser.portfolio_parser import (
    parse_portfolio
)

app = FastAPI()


@app.get("/")
def root():
    return {"status": "ok"}


@app.post("/upload")
async def upload_csv(file: UploadFile = File(...)):
    return parse_portfolio(file.file)