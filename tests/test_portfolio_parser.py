import io
from typing import cast

import pytest
from fastapi import HTTPException

from app.parser.portfolio_parser import parse_portfolio
from app.types import UploadError


def csv_file(text: str) -> io.StringIO:
    return io.StringIO(text)


def test_valid_csv_returns_positions() -> None:
    portfolio = parse_portfolio(csv_file("ticker,quantity\nVOO,10\nQQQ,5\n"))

    assert portfolio == [
        {"ticker": "VOO", "quantity": 10},
        {"ticker": "QQQ", "quantity": 5},
    ]


def test_missing_columns_raises_400() -> None:
    with pytest.raises(HTTPException) as exc_info:
        parse_portfolio(csv_file("ticker\nVOO\n"))

    assert exc_info.value.status_code == 400


def test_non_numeric_quantity_raises_400() -> None:
    with pytest.raises(HTTPException) as exc_info:
        parse_portfolio(csv_file("ticker,quantity\nVOO,not-a-number\n"))

    assert exc_info.value.status_code == 400


def test_ticker_normalized_to_upper_and_stripped() -> None:
    portfolio = parse_portfolio(
        csv_file("ticker,quantity\n voo ,10\n  qqq ,5\n")
    )

    assert [p["ticker"] for p in portfolio] == ["VOO", "QQQ"]


@pytest.mark.parametrize(
    "content, expected_code, expected_message",
    [
        (b"", "empty_file", "The uploaded file is empty."),
        (b"\xff\xfe\x00\x80\x81", "invalid_csv", "The uploaded file is not a valid UTF-8 CSV."),
        (b"ticker,quantity\n", "no_positions", "The portfolio has no positions."),
        (b"ticker,quantity\nVOO,\n", "quantity_blank", "Line 2: quantity is blank."),
        (b"ticker,quantity\nVOO,0\n", "quantity_not_positive", "Line 2: quantity must be greater than zero."),
        (
            b"ticker,quantity\nVOO,5\nQQQ,-2\n",
            "quantity_not_positive",
            "Line 3: quantity must be greater than zero.",
        ),
        (b"ticker,quantity, Ticker\nVOO,1,X\n", "duplicate_columns", "Duplicate columns: ['ticker']"),
        (b"ticker,quantity\nVOO,1\n,5\n", "ticker_blank", "Line 3: ticker is blank."),
        (b"ticker,quantity\n   ,5\n", "ticker_blank", "Line 2: ticker is blank."),
        (b"ticker,quantity\nVOO,inf\n", "quantity_not_finite", "Line 2: quantity must be a finite number."),
    ],
    ids=[
        "empty",
        "binary",
        "header_only",
        "blank_quantity",
        "zero_quantity",
        "negative_quantity",
        "duplicate_columns_ignoring_case_and_spaces",
        "empty_ticker",
        "whitespace_ticker",
        "infinite_quantity",
    ],
)
def test_unusable_upload_raises_400_with_reason(content: bytes, expected_code: str, expected_message: str) -> None:
    with pytest.raises(HTTPException) as exc_info:
        parse_portfolio(io.BytesIO(content))

    assert exc_info.value.status_code == 400
    # Starlette types `detail` as str; the parser puts an `UploadError` there.
    detail = cast(UploadError, exc_info.value.detail)
    assert detail["code"] == expected_code
    assert detail["message"] == expected_message
