"""The only layer coupled to yfinance.

Every call that hits the yfinance API lives here and returns the project's
normalized shapes (``list[RawHolding]``, ``str``). To switch the data source,
replace these functions; the rest of the app (caching, aggregation) does not
know where the data comes from.
"""

import time
from typing import cast

import yfinance as yf
from yfinance.exceptions import YFDataException

from app.types import RawHolding

SECTOR_LOOKUP_DELAY_SECONDS = 0.2


def fetch_etf_holdings(ticker: str) -> list[RawHolding]:
    """Fetch the top-10 holdings of an ETF from yfinance.

    Example RawHolding:
        {'Symbol': 'NVDA', 'Name': 'NVIDIA Corp',
         'holding_percent': 0.075486995, 'etf_price': 701.825}
    """

    etf = yf.Ticker(ticker)
    price = etf.info.get("regularMarketPrice") or etf.info.get("previousClose")

    try:
        df = etf.funds_data.top_holdings
    except YFDataException as e:
        raise ValueError(f"No se pudo obtener holdings para {ticker}: {e}")

    df = df.reset_index()
    df = df.rename(columns={"Holding Percent": "holding_percent"})
    holdings = df.to_dict(orient="records")

    for holding in holdings:
        holding["etf_price"] = price

    return cast(list[RawHolding], holdings)


def fetch_sector(symbol: str) -> str:
    """Fetch a symbol's sector from yfinance, or "Unknown" if unclassified.

    Sleeps `SECTOR_LOOKUP_DELAY_SECONDS` after the call to stay under yfinance
    rate limits. Exceptions propagate; the caller decides how to handle them.
    """
    asset = yf.Ticker(symbol)
    sector: str = asset.info.get("sector", "Unknown")
    time.sleep(SECTOR_LOOKUP_DELAY_SECONDS)
    return sector
