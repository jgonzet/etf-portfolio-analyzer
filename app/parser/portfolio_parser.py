import pandas as pd
from fastapi import HTTPException
from typing import cast
from app.types import Position

REQUIRED_COLUMNS = [
    "ticker",
    "quantity"
]


def _bad_upload(detail: str) -> HTTPException:
    return HTTPException(status_code=400, detail=detail)


def parse_portfolio(file) -> list[Position]:
    """Parses an uploaded portfolio CSV into positions, raising a 400 for anything unusable."""
    try:
        df = pd.read_csv(file)
    except pd.errors.EmptyDataError:
        raise _bad_upload("The uploaded file is empty.")
    except (UnicodeDecodeError, pd.errors.ParserError):
        raise _bad_upload("The uploaded file is not a valid UTF-8 CSV.")

    df.columns = [
        col.strip().lower()
        for col in df.columns
    ]

    missing_columns = [
        col
        for col in REQUIRED_COLUMNS
        if col not in df.columns
    ]

    if missing_columns:
        raise HTTPException(
            status_code=400,
            detail=f"Missing columns: {missing_columns}"
        )

    df = df[REQUIRED_COLUMNS]

    df["ticker"] = (
        df["ticker"]
        .astype(str)
        .str.upper()
        .str.strip()
    )

    if df["ticker"].isnull().any():
        raise HTTPException(
            status_code=400,
            detail="Invalid portfolio format. Please verify your CSV file."
        )

    try:
        df["quantity"] = pd.to_numeric(df["quantity"])
    except Exception:
        raise HTTPException(
            status_code=400,
            detail="Invalid portfolio format. Please verify your CSV file."
        )

    if df.empty:
        raise _bad_upload("The portfolio has no positions.")

    # CSV line number: +1 for the header, +1 because the index starts at 0.
    for row, quantity in zip(df.index + 2, df["quantity"]):
        if pd.isna(quantity):
            raise _bad_upload(f"Line {row}: quantity is blank.")
        if quantity <= 0:
            raise _bad_upload(f"Line {row}: quantity must be greater than zero.")

    return cast(list[Position], df.to_dict(orient="records"))