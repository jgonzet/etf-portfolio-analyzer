"""The only layer coupled to yfinance.

Every call that hits the yfinance API lives here and returns the project's
normalized shapes (``list[RawHolding]``, ``str``). To switch the data source,
replace these functions; the rest of the app (caching, aggregation) does not
know where the data comes from.
"""

import math
import time
from typing import cast

import yfinance as yf
from yfinance.exceptions import YFDataException

from app.types import AssetClassRaw, CompanyProfile, EquityHoldingsRaw, FundOperationsRaw, RawHolding

SECTOR_LOOKUP_DELAY_SECONDS = 0.2


class ETFNotFoundError(Exception):
    """Raised when yfinance can't resolve the ticker at all (invalid/delisted)."""


class ETFFetchError(Exception):
    """Raised when the fetch failed for a transient reason (network, timeout, etc.)."""


def _classify_fund_data_error(ticker: str, e: Exception, what: str) -> Exception:
    """Translate a `funds_data` failure into a typed exception.

    Two things mean "this isn't a valid, accessible fund" (`ETFNotFoundError`):
    `YFDataException` (a real, resolvable ticker that just isn't a fund, e.g.
    a stock) and an HTTP 404 (the ticker doesn't exist at all — confirmed:
    yfinance's `.info` swallows this and returns a near-empty dict instead of
    raising, so `funds_data.*` is the only place this surfaces). Anything else
    (timeouts, 5xx, connection errors) is a transient `ETFFetchError`.
    """
    if isinstance(e, YFDataException):
        return ETFNotFoundError(f"No se pudo obtener {what} para {ticker}: {e}")
    status = getattr(getattr(e, "response", None), "status_code", None)
    if status == 404:
        return ETFNotFoundError(f"Ticker no encontrado: {ticker}")
    return ETFFetchError(f"No se pudo obtener {what} para {ticker}: {e}")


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
    except Exception as e:
        raise _classify_fund_data_error(ticker, e, "holdings") from e

    df = df.reset_index()
    df = df.rename(columns={"Holding Percent": "holding_percent"})
    holdings = df.to_dict(orient="records")

    for holding in holdings:
        holding["etf_price"] = price

    return cast(list[RawHolding], holdings)


def fetch_company_profile(symbol: str) -> CompanyProfile:
    """Fetch a symbol's sector and trailing P/E from yfinance in one call.

    Both come from the same `.info` lookup, so P/E is free once sector is
    already being fetched per-symbol. Sector defaults to "Unknown" if
    unclassified; `pe` is `None` when yfinance has no meaningful trailing
    P/E (missing, non-numeric, or NaN — common for unprofitable companies).
    Sleeps `SECTOR_LOOKUP_DELAY_SECONDS` after the call to stay under
    yfinance rate limits. Exceptions propagate; the caller decides how to
    handle them.
    """
    asset = yf.Ticker(symbol)
    info = asset.info
    sector: str = info.get("sector", "Unknown")
    raw_pe = info.get("trailingPE")
    pe = float(raw_pe) if isinstance(raw_pe, (int, float)) and not math.isnan(raw_pe) else None
    time.sleep(SECTOR_LOOKUP_DELAY_SECONDS)
    return {"sector": sector, "pe": pe}


def fetch_asset_classes(ticker: str) -> AssetClassRaw:
    """Fetch an ETF's asset class breakdown from yfinance, as percent (0-100).

    `funds_data.asset_classes` returns fractions (0-1) keyed by
    `stockPosition`/`bondPosition`/`cashPosition`/`preferredPosition`/
    `convertiblePosition`/`otherPosition`; convertible/other are dropped as
    marginal (see docs/insights.md).
    """
    etf = yf.Ticker(ticker)
    try:
        raw = etf.funds_data.asset_classes
    except Exception as e:
        raise _classify_fund_data_error(ticker, e, "asset classes") from e

    return {
        "stock_pct": raw.get("stockPosition", 0.0) * 100,
        "bond_pct": raw.get("bondPosition", 0.0) * 100,
        "cash_pct": raw.get("cashPosition", 0.0) * 100,
        "preferred_pct": raw.get("preferredPosition", 0.0) * 100,
    }


def fetch_equity_holdings(ticker: str) -> EquityHoldingsRaw:
    """Fetch an ETF's equity valuation metrics (P/E, P/B, P/S, P/CF) from yfinance.

    `funds_data.equity_holdings` returns a DataFrame with the ticker as the
    column and metrics as the index, already stored as an inverted yield
    (e.g. `1 / PE`) rather than the ratio itself — inverted back here.
    `Median Market Cap`/`3 Year Earnings Growth` come back `<NA>` on the ETFs
    tested and are dropped (see docs/insights.md).
    """
    etf = yf.Ticker(ticker)
    try:
        df = etf.funds_data.equity_holdings
    except Exception as e:
        raise _classify_fund_data_error(ticker, e, "equity holdings") from e

    column = df[ticker]
    return {
        "pe": 1 / float(column["Price/Earnings"]),
        "pb": 1 / float(column["Price/Book"]),
        "ps": 1 / float(column["Price/Sales"]),
        "pcf": 1 / float(column["Price/Cashflow"]),
    }


def fetch_fund_operations(ticker: str) -> FundOperationsRaw:
    """Fetch an ETF's expense ratio from yfinance, as percent (0-100).

    `funds_data.fund_operations` returns a DataFrame with the ticker as the
    column and `Annual Report Expense Ratio` (a fraction, 0-1) as one of the
    index rows.
    """
    etf = yf.Ticker(ticker)
    try:
        df = etf.funds_data.fund_operations
    except Exception as e:
        raise _classify_fund_data_error(ticker, e, "fund operations") from e

    expense_ratio = float(df[ticker]["Annual Report Expense Ratio"])
    return {"expense_ratio_pct": expense_ratio * 100}
