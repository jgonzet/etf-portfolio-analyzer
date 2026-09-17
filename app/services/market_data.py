import logging
import os
from pathlib import Path
from typing import cast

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


def get_etf_holdings(ticker: str) -> list[RawHolding]:
    """Return an ETF's holdings, cached on disk with a TTL.

    On a failed refetch of an expired entry, serves the stale copy and logs a
    warning instead of failing.
    """
    if CACHE_ENABLED:
        cached = _holdings_cache.get(ticker)
        if cached is not None:
            return cast(list[RawHolding], cached)

    try:
        holdings = provider.fetch_etf_holdings(ticker)
    except Exception:
        if CACHE_ENABLED:
            stale = _holdings_cache.get_stale(ticker)
            if stale is not None:
                logger.warning(
                    "Serving stale cached holdings for %s (refetch failed)", ticker
                )
                return cast(list[RawHolding], stale)
        raise

    if CACHE_ENABLED:
        _holdings_cache.set(ticker, holdings)
    return holdings


def get_asset_classes(ticker: str) -> AssetClassRaw:
    """Return an ETF's asset class breakdown, cached on disk with a TTL.

    On a failed refetch of an expired entry, serves the stale copy and logs a
    warning instead of failing. Re-raises if nothing is cached at all.
    """
    if CACHE_ENABLED:
        cached = _asset_classes_cache.get(ticker)
        if cached is not None:
            return cast(AssetClassRaw, cached)

    try:
        asset_classes = provider.fetch_asset_classes(ticker)
    except Exception:
        if CACHE_ENABLED:
            stale = _asset_classes_cache.get_stale(ticker)
            if stale is not None:
                logger.warning(
                    "Serving stale cached asset classes for %s (refetch failed)", ticker
                )
                return cast(AssetClassRaw, stale)
        raise

    if CACHE_ENABLED:
        _asset_classes_cache.set(ticker, asset_classes)
    return asset_classes


def get_equity_holdings(ticker: str) -> EquityHoldingsRaw:
    """Return an ETF's equity valuation metrics, cached on disk with a TTL.

    On a failed refetch of an expired entry, serves the stale copy and logs a
    warning instead of failing. Re-raises if nothing is cached at all.
    """
    if CACHE_ENABLED:
        cached = _equity_holdings_cache.get(ticker)
        if cached is not None:
            return cast(EquityHoldingsRaw, cached)

    try:
        equity_holdings = provider.fetch_equity_holdings(ticker)
    except Exception:
        if CACHE_ENABLED:
            stale = _equity_holdings_cache.get_stale(ticker)
            if stale is not None:
                logger.warning(
                    "Serving stale cached equity holdings for %s (refetch failed)", ticker
                )
                return cast(EquityHoldingsRaw, stale)
        raise

    if CACHE_ENABLED:
        _equity_holdings_cache.set(ticker, equity_holdings)
    return equity_holdings


def get_fund_operations(ticker: str) -> FundOperationsRaw:
    """Return an ETF's fund operations (expense ratio), cached on disk with a TTL.

    On a failed refetch of an expired entry, serves the stale copy and logs a
    warning instead of failing. Re-raises if nothing is cached at all.
    """
    if CACHE_ENABLED:
        cached = _fund_operations_cache.get(ticker)
        if cached is not None:
            return cast(FundOperationsRaw, cached)

    try:
        fund_operations = provider.fetch_fund_operations(ticker)
    except Exception:
        if CACHE_ENABLED:
            stale = _fund_operations_cache.get_stale(ticker)
            if stale is not None:
                logger.warning(
                    "Serving stale cached fund operations for %s (refetch failed)", ticker
                )
                return cast(FundOperationsRaw, stale)
        raise

    if CACHE_ENABLED:
        _fund_operations_cache.set(ticker, fund_operations)
    return fund_operations

