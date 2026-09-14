import logging
import os
from pathlib import Path
from typing import cast

from app.services import market_data_provider as provider
from app.services.cache import CacheBackend, JsonFileCache
from app.types import (
    AssetClassRaw,
    EquityHoldingsRaw,
    ExcludedETF,
    FundOperationsRaw,
    Position,
    RawHolding,
    Holding,
    ExposureBySymbol,
    SectorAccumulator,
    SectorExposure,
)

logger = logging.getLogger(__name__)

CACHE_ENABLED = os.environ.get("ETF_CACHE_ENABLED", "1").lower() not in ("0", "false", "no")
CACHE_DIR = Path(os.environ.get("ETF_CACHE_DIR", ".cache"))
CACHE_TTL_SECONDS = float(os.environ.get("ETF_CACHE_TTL_SECONDS", 3 * 24 * 60 * 60))  # 3 days

_holdings_cache: CacheBackend = JsonFileCache(CACHE_DIR / "etf_holdings.json", CACHE_TTL_SECONDS)
_sector_cache: CacheBackend = JsonFileCache(CACHE_DIR / "sectors.json", CACHE_TTL_SECONDS)
_asset_classes_cache: CacheBackend = JsonFileCache(CACHE_DIR / "asset_classes.json", CACHE_TTL_SECONDS)
_equity_holdings_cache: CacheBackend = JsonFileCache(CACHE_DIR / "equity_holdings.json", CACHE_TTL_SECONDS)
_fund_operations_cache: CacheBackend = JsonFileCache(CACHE_DIR / "fund_operations.json", CACHE_TTL_SECONDS)


def get_sector(symbol: str) -> str:
    """Return a symbol's sector, cached on disk. Falls back to "Unknown" on failure."""
    if CACHE_ENABLED:
        cached = _sector_cache.get(symbol)
        if cached is not None:
            return cast(str, cached)

    try:
        sector = provider.fetch_sector(symbol)
    except Exception:
        if CACHE_ENABLED:
            stale = _sector_cache.get_stale(symbol)
            if stale is not None:
                return cast(str, stale)
        return "Unknown"

    if CACHE_ENABLED:
        _sector_cache.set(symbol, sector)
    return sector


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


def get_all_holdings(portfolio: list[Position]) -> tuple[list[Holding], list[ExcludedETF]]:
    """Builds a list[Holding] from a portfolio. Does not yet merge ETFs that repeat.

    Excludes ETFs whose data couldn't be fetched instead of dropping them
    silently, distinguishing an invalid/delisted ticker (`not_found`) from a
    transient failure (`fetch_error`).

    Example holding:
        {"Symbol": "NVDA", "Name": "NVIDIA Corp",
         "holding_percent": 0.075486995, "etf_price": 701.65,
         "sector": "Technology", "etf": "VOO", "quantity": 10}
    """

    all_holdings: list[Holding] = []
    excluded: list[ExcludedETF] = []

    for position in portfolio:
        ticker = position["ticker"]
        quantity = position["quantity"]

        try:
            raw_holdings = get_etf_holdings(ticker)

            for raw_holding in raw_holdings:
                symbol = raw_holding.get("Symbol")

                holding: Holding = {
                    **raw_holding,
                    "sector": get_sector(symbol),
                    "etf": ticker,
                    "quantity": quantity,
                }

                all_holdings.append(holding)
        except provider.ETFNotFoundError as e:
            excluded.append({"ticker": ticker, "reason": "not_found", "detail": str(e)})
        except Exception as e:
            excluded.append({"ticker": ticker, "reason": "fetch_error", "detail": str(e)})

    return all_holdings, excluded


def weight_by_exposure(holdings: list[Holding]) -> list[ExposureBySymbol]:
    """Groups holdings by symbol and tracks how much each ETF contributes.

    Example:
        {"symbol": "NVDA", "name": "NVIDIA Corp", "sector": "Technology",
         "total_exposure": 815.5456732675,
         "exposure_by_etf": {"VOO": 529.6545004175, "QQQ": 285.89117285}}
    """

    exposed: dict[str, ExposureBySymbol] = {}

    for holding in holdings:
        symbol = holding["Symbol"]
        etf = holding["etf"]
        dollar_exposure = (
            holding["etf_price"]
            * holding["holding_percent"]
            * holding["quantity"]
        )

        if symbol not in exposed:
            exposed[symbol] = {
                "symbol": symbol,
                "name": holding["Name"],
                "sector": holding["sector"],
                "total_exposure": 0,
                "exposure_by_etf": {}
            }

        exposed[symbol]["total_exposure"] += dollar_exposure
        exposed[symbol]["exposure_by_etf"][etf] = (
            exposed[symbol]["exposure_by_etf"].get(etf, 0) + dollar_exposure
        )

    return list(exposed.values())


def group_by_sector(weighted: list[ExposureBySymbol]) -> list[SectorExposure]:
    """Aggregates per-symbol exposure into per-sector totals, with each sector's share of the portfolio.

    Example:
        {"sector": "Technology", "total_exposure": 1101.44, "percent": 62.5,
         "exposure_by_etf": {"VOO": 815.55, "QQQ": 285.89}}
    """
    total = sum(h["total_exposure"] for h in weighted)
    sectors: dict[str, SectorAccumulator] = {}

    for holding in weighted:
        sector = holding["sector"]

        if sector not in sectors:
            sectors[sector] = {
                "sector": sector,
                "total_exposure": 0,
                "exposure_by_etf": {}
            }

        sectors[sector]["total_exposure"] += holding["total_exposure"]

        for etf, amount in holding["exposure_by_etf"].items():
            sectors[sector]["exposure_by_etf"][etf] = (
                sectors[sector]["exposure_by_etf"].get(etf, 0) + amount
            )

    return [
        {
            "sector": data["sector"],
            "total_exposure": round(data["total_exposure"], 2),
            "percent": round((data["total_exposure"] / total) * 100, 2) if total else 0.0,
            "exposure_by_etf": {
                etf: round(amount, 2)
                for etf, amount in data["exposure_by_etf"].items()
            }
        }
        for data in sectors.values()
    ]
