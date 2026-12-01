import logging
import os
from pathlib import Path
from typing import Callable, TypeVar, cast

from app.services import market_data_provider as provider
from app.services.cache import CacheBackend, JsonFileCache
from app.types import (
    AssetClassRaw,
    CompanyProfile,
    UNAVAILABLE_SECTOR,
    DataIssue,
    EquityHoldingsRaw,
    ETFDataset,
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


def _stale_copy(
    cache: CacheBackend, key: str, dataset: ETFDataset, etf: str, issues: list[DataIssue]
) -> object | None:
    """Return the expired copy of `key`, or None if never cached.

    When there is one, logs a warning and appends a `stale_cache` issue for
    `etf` to `issues`: the caller is about to serve old data.
    """
    stale = cache.get_stale(key)
    if stale is None:
        return None
    logger.warning("Serving stale cached %s for %s (refetch failed)", dataset, key)
    age = cache.age_seconds(key) or 0.0
    issues.append(
        {
            "code": "stale_cache",
            "etf": etf,
            "dataset": dataset,
            "age_days": int(age // 86400),
        }
    )
    return stale


def _store(cache: CacheBackend, key: str, value: object) -> None:
    """Save `value` in `cache`; a failed write is only logged, since the caller already has the value."""
    try:
        cache.set(key, value)
    except Exception:
        logger.warning("Could not cache %s; serving it uncached", key, exc_info=True)


def get_company_profile(symbol: str, etf: str, issues: list[DataIssue]) -> CompanyProfile:
    """Return a symbol's sector and trailing P/E, cached on disk together
    (same underlying yfinance call), for a holding of `etf`. On failure with
    nothing cached, stale or otherwise, falls back to `UNAVAILABLE_SECTOR` and a
    `None` P/E, and appends a `dataset_omitted` issue for `etf`. The fallback is
    never cached, so the next request retries the lookup.
    """
    if CACHE_ENABLED:
        cached = _company_profile_cache.get(symbol)
        if cached is not None:
            return cast(CompanyProfile, cached)

    try:
        profile = provider.fetch_company_profile(symbol)
    except Exception as e:
        if CACHE_ENABLED:
            stale = _stale_copy(_company_profile_cache, symbol, "company_profiles", etf, issues)
            if stale is not None:
                return cast(CompanyProfile, stale)
        logger.warning("No company profile for %s (%s): lookup failed: %s", symbol, etf, e)
        issues.append({"code": "dataset_omitted", "etf": etf, "dataset": "company_profiles"})
        return {"sector": UNAVAILABLE_SECTOR, "pe": None}

    if CACHE_ENABLED:
        _store(_company_profile_cache, symbol, profile)
    return profile


def _cached_fetch(
    cache: CacheBackend,
    key: str,
    fetch: Callable[[str], T],
    dataset: ETFDataset,
    etf: str,
    issues: list[DataIssue],
) -> T:
    """Return `key` from `cache`, fetching and storing it on a miss.

    On a failed refetch of an expired entry, serves the stale copy, logs a
    warning and appends a `stale_cache` issue for `etf` to `issues` instead of
    failing. Re-raises if nothing is cached at all.
    """
    if CACHE_ENABLED:
        cached = cache.get(key)
        if cached is not None:
            return cast(T, cached)

    try:
        value = fetch(key)
    except Exception:
        if CACHE_ENABLED:
            stale = _stale_copy(cache, key, dataset, etf, issues)
            if stale is not None:
                return cast(T, stale)
        raise

    if CACHE_ENABLED:
        _store(cache, key, value)
    return value


def get_etf_holdings(ticker: str, issues: list[DataIssue]) -> list[RawHolding]:
    """Return an ETF's holdings, cached on disk with a TTL."""
    return _cached_fetch(
        _holdings_cache, ticker, provider.fetch_etf_holdings, "holdings", ticker, issues
    )


def get_asset_classes(ticker: str, issues: list[DataIssue]) -> AssetClassRaw:
    """Return an ETF's asset class breakdown, cached on disk with a TTL."""
    return _cached_fetch(
        _asset_classes_cache, ticker, provider.fetch_asset_classes, "asset_classes", ticker, issues
    )


def get_equity_holdings(ticker: str, issues: list[DataIssue]) -> EquityHoldingsRaw:
    """Return an ETF's equity valuation metrics, cached on disk with a TTL."""
    return _cached_fetch(
        _equity_holdings_cache,
        ticker,
        provider.fetch_equity_holdings,
        "equity_holdings",
        ticker,
        issues,
    )
