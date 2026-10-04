"""Builds the shared `MetricContext` that every registered metric receives.

Computed once per request so metrics that share the same base data (e.g.
overlap and concentration both read `weighted`) don't recompute it.
"""

import logging
from typing import Callable, Iterable, TypedDict, TypeVar

from app.services import market_data_provider as provider
from app.services.market_data import (
    get_asset_classes,
    get_company_profile,
    get_equity_holdings,
    get_etf_holdings,
)
from app.types import (
    NO_SECTOR,
    AssetClassRaw,
    DataIssue,
    EquityHoldingsRaw,
    ETFDataset,
    ExposureBySymbol,
    Holding,
    Position,
)

logger = logging.getLogger(__name__)

T = TypeVar("T")


class MetricContext(TypedDict):
    holdings: list[Holding]
    weighted: list[ExposureBySymbol]
    etf_usd_exposure: dict[str, float]
    total_usd_exposure: float
    issues: list[DataIssue]
    asset_classes: dict[str, AssetClassRaw]
    equity_holdings: dict[str, EquityHoldingsRaw]


def build_context(portfolio: list[Position]) -> MetricContext:
    issues: list[DataIssue] = []
    holdings = _build_holdings(portfolio, issues)
    weighted = _weight_by_exposure(holdings)
    etf_usd_exposure = _etf_usd_exposure(portfolio, holdings)
    etfs = etf_usd_exposure.keys()
    # fetched before the dict is built: they append to `issues` too
    asset_classes = _fetch_by_etf(etfs, get_asset_classes, "asset_classes", issues)
    equity_holdings = _fetch_by_etf(etfs, get_equity_holdings, "equity_holdings", issues)

    return {
        "holdings": holdings,
        "weighted": weighted,
        "etf_usd_exposure": etf_usd_exposure,
        "total_usd_exposure": sum(etf_usd_exposure.values()),
        "issues": _unique_issues(issues),
        "asset_classes": asset_classes,
        "equity_holdings": equity_holdings,
    }


def _unique_issues(issues: list[DataIssue]) -> list[DataIssue]:
    """Keeps the first issue per (code, ETF, dataset).

    A ticker repeated in the portfolio is fetched once per position, so the
    same failure would otherwise be reported once per repetition.
    """
    seen: set[tuple[str, str, object]] = set()
    unique: list[DataIssue] = []
    for issue in issues:
        key = (issue["code"], issue["etf"], issue.get("dataset"))
        if key not in seen:
            seen.add(key)
            unique.append(issue)
    return unique


def _fetch_by_etf(
    etfs: Iterable[str],
    fetch: Callable[[str, list[DataIssue]], T],
    dataset: ETFDataset,
    issues: list[DataIssue],
) -> dict[str, T]:
    """Fetches per-ETF data, omitting any ETF whose fetch fails.

    Each omission is logged and reported as a `dataset_omitted` issue.
    """
    result: dict[str, T] = {}
    for etf in etfs:
        try:
            result[etf] = fetch(etf, issues)
        except Exception:
            logger.warning("Omitting %s for %s (fetch failed)", dataset, etf, exc_info=True)
            issues.append({"code": "dataset_omitted", "etf": etf, "dataset": dataset})
    return result


def _etf_usd_exposure(portfolio: list[Position], holdings: list[Holding]) -> dict[str, float]:
    """`quantity * etf_price` per ETF — the real dollar amount invested in the fund.

    Deliberately not a sum over `ExposureBySymbol`/`exposure_by_etf`: that only
    covers yfinance's top-10 holdings per ETF, which systematically
    underestimates the real position size and would silently skew every
    metric that weights by this number (asset_class, valuation).
    """
    quantity_by_etf: dict[str, float] = {}
    for position in portfolio:
        quantity_by_etf[position["ticker"]] = (
            quantity_by_etf.get(position["ticker"], 0) + position["quantity"]
        )

    price_by_etf: dict[str, float] = {}
    for holding in holdings:
        price_by_etf.setdefault(holding["etf"], holding["etf_price"])

    return {
        etf: quantity_by_etf[etf] * price
        for etf, price in price_by_etf.items()
    }


def _build_holdings(portfolio: list[Position], issues: list[DataIssue]) -> list[Holding]:
    """Builds a list[Holding] from a portfolio. Does not yet merge ETFs that repeat.

    An ETF whose data couldn't be fetched is left out and reported in `issues`
    as `etf_excluded`, distinguishing an invalid/delisted ticker (`not_found`),
    a transient failure (`fetch_error`) and an empty answer (`no_holdings`).
    The exception goes to the log.

    Example holding:
        {"Symbol": "NVDA", "Name": "NVIDIA Corp",
         "holding_percent": 0.075486995, "etf_price": 701.65,
         "sector": "Technology", "pe": 45.2, "etf": "VOO", "quantity": 10}
    """

    all_holdings: list[Holding] = []

    for position in portfolio:
        ticker = position["ticker"]
        quantity = position["quantity"]

        try:
            raw_holdings = get_etf_holdings(ticker, issues)
            if not raw_holdings:
                logger.warning("Excluding %s (no holdings returned)", ticker)
                issues.append({"code": "etf_excluded", "etf": ticker, "reason": "no_holdings"})
                continue

            for raw_holding in raw_holdings:
                symbol = raw_holding.get("Symbol")
                profile = get_company_profile(symbol, ticker, issues)

                holding: Holding = {
                    **raw_holding,
                    "sector": profile["sector"],
                    "pe": profile["pe"],
                    "etf": ticker,
                    "quantity": quantity,
                }

                all_holdings.append(holding)
        except provider.ETFNotFoundError:
            logger.warning("Excluding %s (not found)", ticker)
            issues.append({"code": "etf_excluded", "etf": ticker, "reason": "not_found"})
        except Exception:
            logger.warning("Excluding %s (fetch failed)", ticker, exc_info=True)
            issues.append({"code": "etf_excluded", "etf": ticker, "reason": "fetch_error"})

    return all_holdings


def _weight_by_exposure(holdings: list[Holding]) -> list[ExposureBySymbol]:
    """Groups holdings by symbol and tracks how much each ETF contributes.

    The sector and P/E are those of the first holding of the symbol, unless
    that one has no sector (`NO_SECTOR`) and a later one does.

    Example:
        {"symbol": "NVDA", "name": "NVIDIA Corp", "sector": "Technology",
         "pe": 45.2, "total_exposure": 815.5456732675,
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
                "pe": holding["pe"],
                "total_exposure": 0,
                "exposure_by_etf": {}
            }

        # The same symbol can come from several ETFs, and only some of their lookups may have
        # failed: a real sector (and the P/E that came with it) beats a placeholder.
        if exposed[symbol]["sector"] in NO_SECTOR and holding["sector"] not in NO_SECTOR:
            exposed[symbol]["sector"] = holding["sector"]
            exposed[symbol]["pe"] = holding["pe"]

        exposed[symbol]["total_exposure"] += dollar_exposure
        exposed[symbol]["exposure_by_etf"][etf] = (
            exposed[symbol]["exposure_by_etf"].get(etf, 0) + dollar_exposure
        )

    return list(exposed.values())
