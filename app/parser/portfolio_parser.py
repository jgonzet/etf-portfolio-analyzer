import math

import pandas as pd
from fastapi import HTTPException
from typing import cast
from app.types import Position, UploadError, UploadErrorCode

REQUIRED_COLUMNS = [
    "ticker",
    "quantity"
]


def _bad_upload(code: UploadErrorCode, message: str, **extra: int | list[str]) -> HTTPException:
    """Builds the 400 for an unusable upload, with its `UploadError` body."""
    detail = cast(UploadError, {"code": code, "message": message, **extra})
    return HTTPException(status_code=400, detail=detail)


def parse_portfolio(file) -> list[Position]:
    """Parses an uploaded portfolio CSV into positions, raising a 400 for anything unusable."""
    try:
        df = pd.read_csv(file)
    except pd.errors.EmptyDataError:
        raise _bad_upload("empty_file", "The uploaded file is empty.")
    except (UnicodeDecodeError, pd.errors.ParserError):
        raise _bad_upload("invalid_csv", "The uploaded file is not a valid UTF-8 CSV.")

    df.columns = [
        col.strip().lower()
        for col in df.columns
    ]

    # Headers that only differ in case or spacing collapse into one name here.
    duplicate_columns = sorted({col for col in df.columns if list(df.columns).count(col) > 1})
    if duplicate_columns:
        raise _bad_upload(
            "duplicate_columns", f"Duplicate columns: {duplicate_columns}", columns=duplicate_columns
        )

    missing_columns = [
        col
        for col in REQUIRED_COLUMNS
        if col not in df.columns
    ]

    if missing_columns:
        raise _bad_upload(
            "missing_columns", f"Missing columns: {missing_columns}", columns=missing_columns
        )

    df = df[REQUIRED_COLUMNS]

    df["ticker"] = (
        df["ticker"]
        .astype(str)
        .str.upper()
        .str.strip()
    )

    try:
        df["quantity"] = pd.to_numeric(df["quantity"])
    except Exception:
        raise _bad_upload("invalid_format", "Invalid portfolio format. Please verify your CSV file.")

    if df.empty:
        raise _bad_upload("no_positions", "The portfolio has no positions.")

    # CSV line number: +1 for the header, +1 because the index starts at 0.
    for row, ticker, quantity in zip(df.index + 2, df["ticker"], df["quantity"]):
        if pd.isna(ticker) or ticker == "":
            raise _bad_upload("ticker_blank", f"Line {row}: ticker is blank.", line=int(row))
        if pd.isna(quantity):
            raise _bad_upload("quantity_blank", f"Line {row}: quantity is blank.", line=int(row))
        if not math.isfinite(quantity):
            raise _bad_upload(
                "quantity_not_finite", f"Line {row}: quantity must be a finite number.", line=int(row)
            )
        if quantity <= 0:
            raise _bad_upload(
                "quantity_not_positive", f"Line {row}: quantity must be greater than zero.", line=int(row)
            )

    return cast(list[Position], df.to_dict(orient="records"))
