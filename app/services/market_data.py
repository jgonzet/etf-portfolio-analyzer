import logging
import os
from pathlib import Path
from typing import Callable, TypeVar, cast

from app.services import market_data_provider as provider
from app.services.cache import CacheBackend, JsonFileCache
from app.types import (
    AssetClassRaw,
    CompanyProfile,
    EquityHoldingsRaw,
    FundOperationsRaw,
    RawHolding,
)

logger = logging.getLogger(__name__)

T = TypeVar("T")

CACHE_ENABLED = os.environ.get("ETF_CACHE_ENABLED", "1").lower() not in ("0", "false", "no")
CACHE_DIR = Path(os.environ.get("ETF_CACHE_DIR", ".cache"))
CACHE_TTL_SECONDS = float(os.environ.get("ETF_CACHE_TTL_SECONDS", 3 * 24 * 60 * 60))  # 3 days

_holdings_cache: CacheBackend = JsonFileCache(CACHE_DIR / "etf_holdings.json", CACHE_TTL_SECONDS)
_company_profile_cache: CacheBackend = JsonFileCache(CACHE_DIR / "company_profiles.json", CACHE_TTL_SECONDS)
_asset_classes_cache: CacheBackend = JsonFileCache(CACHE_DIR / "asset_classes.json", CACHE_TTL_SECONDS)
_equity_holdings_cache: CacheBackend = JsonFileCache(CACHE_DIR / "equity_holdings.json", CACHE_TTL_SECONDS)
_fund_operations_cache: CacheBackend = JsonFileCache(CACHE_DIR / "fund_operations.json", CACHE_TTL_SECONDS)


def get_company_profile(symbol: str) -> CompanyProfile:
    """Return a symbol's sector and trailing P/E, cached on disk together
    (same underlying yfinance call). Falls back to `{"sector": "Unknown",
    "pe": None}` on failure with nothing cached, stale or otherwise.
    """
    if CACHE_ENABLED:
        cached = _company_profile_cache.get(symbol)
        if cached is not None:
            return cast(CompanyProfile, cached)

    try:
        profile = provider.fetch_company_profile(symbol)
    except Exception:
        if CACHE_ENABLED:
            stale = _company_profile_cache.get_stale(symbol)
            if stale is not None:
                return cast(CompanyProfile, stale)
        return {"sector": "Unknown", "pe": None}

    if CACHE_ENABLED:
        _company_profile_cache.set(symbol, profile)
    return profile


def _cached_fetch(
    cache: CacheBackend, key: str, fetch: Callable[[str], T], label: str
) -> T:
    """Return `key` from `cache`, fetching and storing it on a miss.

    On a failed refetch of an expired entry, serves the stale copy and logs a
    warning instead of failing. Re-raises if nothing is cached at all.
    """
    if CACHE_ENABLED:
        cached = cache.get(key)
        if cached is not None:
            return cast(T, cached)

    try:
        value = fetch(key)
    except Exception:
        if CACHE_ENABLED:
            stale = cache.get_stale(key)
            if stale is not None:
                logger.warning(
                    "Serving stale cached %s for %s (refetch failed)", label, key
                )
                return cast(T, stale)
        raise

    if CACHE_ENABLED:
        cache.set(key, value)
    return value


def get_etf_holdings(ticker: str) -> list[RawHolding]:
    """Return an ETF's holdings, cached on disk with a TTL."""
    return _cached_fetch(_holdings_cache, ticker, provider.fetch_etf_holdings, "holdings")


def get_asset_classes(ticker: str) -> AssetClassRaw:
    """Return an ETF's asset class breakdown, cached on disk with a TTL."""
    return _cached_fetch(
        _asset_classes_cache, ticker, provider.fetch_asset_classes, "asset classes"
    )


def get_equity_holdings(ticker: str) -> EquityHoldingsRaw:
    """Return an ETF's equity valuation metrics, cached on disk with a TTL."""
    return _cached_fetch(
        _equity_holdings_cache, ticker, provider.fetch_equity_holdings, "equity holdings"
    )


def get_fund_operations(ticker: str) -> FundOperationsRaw:
    """Return an ETF's fund operations (expense ratio), cached on disk with a TTL."""
    return _cached_fetch(
        _fund_operations_cache, ticker, provider.fetch_fund_operations, "fund operations"
    )
