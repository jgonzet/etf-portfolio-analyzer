from typing import cast

import pandas as pd
from fastapi import HTTPException

from app.types import Position

REQUIRED_COLUMNS = [
    "ticker",
    "quantity"
]


def parse_portfolio(file) -> list[Position]:
    df = pd.read_csv(file)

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

    return cast(list[Position], df.to_dict(orient="records"))