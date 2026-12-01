"""The only layer coupled to yfinance.

Every call that hits the yfinance API lives here and returns the project's
normalized shapes (``RawHolding`` list, ``CompanyProfile``, ``AssetClassRaw``,
``EquityHoldingsRaw``; see ``app/types.py``). To switch the data source,
replace these functions; the rest of the app (caching, aggregation) does not
know where the data comes from.
"""

import math
import time
from typing import cast

import yfinance as yf
from yfinance.exceptions import YFDataException

from app.types import UNKNOWN_SECTOR, AssetClassRaw, CompanyProfile, EquityHoldingsRaw, RawHolding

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
        return ETFNotFoundError(f"Could not fetch {what} for {ticker}: {e}")
    status = getattr(getattr(e, "response", None), "status_code", None)
    if status == 404:
        return ETFNotFoundError(f"Ticker not found: {ticker}")
    return ETFFetchError(f"Could not fetch {what} for {ticker}: {e}")


def _finite(value: object) -> float | None:
    """`value` as a float, or None when it is missing, not a number, NaN or infinite."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(value) else None


def fetch_etf_holdings(ticker: str) -> list[RawHolding]:
    """Fetch the top-10 holdings of an ETF from yfinance.

    Example RawHolding:
        {'Symbol': 'NVDA', 'Name': 'NVIDIA Corp',
         'holding_percent': 0.075486995, 'etf_price': 701.825}
    """

    etf = yf.Ticker(ticker)

    try:
        info = etf.info
        price = _finite(info.get("regularMarketPrice")) or _finite(info.get("previousClose"))
        df = etf.funds_data.top_holdings
    except Exception as e:
        raise _classify_fund_data_error(ticker, e, "holdings") from e

    # Checked after `funds_data`: for a nonexistent ticker `.info` comes back
    # near-empty (no price), and the 404 from `funds_data` must win as not_found.
    if price is None:
        raise ETFFetchError(f"No price available for {ticker}")

    df = df.reset_index()
    df = df.rename(columns={"Holding Percent": "holding_percent"})
    holdings = df.to_dict(orient="records")

    for holding in holdings:
        holding["etf_price"] = price

    return cast(list[RawHolding], holdings)


def fetch_company_profile(symbol: str) -> CompanyProfile:
    """Fetch a symbol's sector and trailing P/E from yfinance in one call.

    Both come from the same `.info` lookup, so P/E is free once sector is
    already being fetched per-symbol. Sector defaults to `UNKNOWN_SECTOR` if
    unclassified; `pe` is `None` when yfinance has no meaningful trailing
    P/E (missing, non-numeric, or NaN — common for unprofitable companies).
    Sleeps `SECTOR_LOOKUP_DELAY_SECONDS` after the call to stay under
    yfinance rate limits. Exceptions propagate; the caller decides how to
    handle them.
    """
    asset = yf.Ticker(symbol)
    info = asset.info
    sector: str = info.get("sector", UNKNOWN_SECTOR)
    raw_pe = info.get("trailingPE")
    pe = float(raw_pe) if isinstance(raw_pe, (int, float)) and not math.isnan(raw_pe) else None
    time.sleep(SECTOR_LOOKUP_DELAY_SECONDS)
    return {"sector": sector, "pe": pe}


def fetch_asset_classes(ticker: str) -> AssetClassRaw:
    """Fetch an ETF's asset class breakdown from yfinance, as percent (0-100).

    `funds_data.asset_classes` returns fractions (0-1) keyed by
    `stockPosition`/`bondPosition`/`cashPosition`/`preferredPosition`/
    `convertiblePosition`/`otherPosition`; convertible/other are dropped as
    marginal (see docs/INSIGHTS.md). A missing category is 0; a value that is
    not a finite number raises `ETFFetchError`, so the ETF is left out instead
    of turning the portfolio's weighted split into NaN.
    """
    etf = yf.Ticker(ticker)
    try:
        raw = etf.funds_data.asset_classes
    except Exception as e:
        raise _classify_fund_data_error(ticker, e, "asset classes") from e

    def _pct(key: str) -> float:
        fraction = _finite(raw.get(key, 0.0))
        if fraction is None:
            raise ETFFetchError(f"Invalid {key} for {ticker}: {raw.get(key)!r}")
        return fraction * 100

    return {
        "stock_pct": _pct("stockPosition"),
        "bond_pct": _pct("bondPosition"),
        "cash_pct": _pct("cashPosition"),
        "preferred_pct": _pct("preferredPosition"),
    }


def fetch_equity_holdings(ticker: str) -> EquityHoldingsRaw:
    """Fetch an ETF's P/E from yfinance.

    `funds_data.equity_holdings` returns a DataFrame with the ticker as the
    column and metrics as the index, already stored as an inverted yield
    (`1 / PE`) rather than the ratio itself — inverted back here. Only P/E is
    kept (see docs/DECISIONS.md, 2026-10-03). A missing, non-finite or
    non-positive yield (no earnings) raises `ETFFetchError`: the ETF is left
    out of the weighted P/E instead of turning it into NaN.
    """
    etf = yf.Ticker(ticker)
    try:
        df = etf.funds_data.equity_holdings
    except Exception as e:
        raise _classify_fund_data_error(ticker, e, "equity holdings") from e

    try:
        raw_yield = df[ticker]["Price/Earnings"]
    except (KeyError, TypeError) as e:
        raise ETFFetchError(f"No P/E for {ticker}") from e
    earnings_yield = _finite(raw_yield.item() if hasattr(raw_yield, "item") else raw_yield)
    if earnings_yield is None or earnings_yield <= 0:
        raise ETFFetchError(f"Invalid P/E yield for {ticker}: {raw_yield!r}")
    return {"pe": 1 / earnings_yield}
