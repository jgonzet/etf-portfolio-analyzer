"""Builds the shared `MetricContext` that every registered metric receives.

Computed once per request so metrics that share the same base data (e.g.
overlap and concentration both read `weighted`) don't recompute it.
"""

from typing import Callable, Iterable, TypedDict, TypeVar

from app.services import market_data_provider as provider
from app.services.market_data import (
    get_asset_classes,
    get_company_profile,
    get_equity_holdings,
    get_etf_holdings,
    get_fund_operations,
)
from app.types import (
    AssetClassRaw,
    EquityHoldingsRaw,
    ExcludedETF,
    ExposureBySymbol,
    FundOperationsRaw,
    Holding,
    Position,
)

T = TypeVar("T")


class MetricContext(TypedDict):
    portfolio: list[Position]
    holdings: list[Holding]
    weighted: list[ExposureBySymbol]
    etf_usd_exposure: dict[str, float]
    total_usd_exposure: float
    excluded: list[ExcludedETF]
    asset_classes: dict[str, AssetClassRaw]
    equity_holdings: dict[str, EquityHoldingsRaw]
    fund_operations: dict[str, FundOperationsRaw]


def build_context(portfolio: list[Position]) -> MetricContext:
    holdings, excluded = _build_holdings(portfolio)
    weighted = _weight_by_exposure(holdings)
    etf_usd_exposure = _etf_usd_exposure(portfolio, holdings)
    etfs = etf_usd_exposure.keys()

    return {
        "portfolio": portfolio,
        "holdings": holdings,
        "weighted": weighted,
        "etf_usd_exposure": etf_usd_exposure,
        "total_usd_exposure": sum(etf_usd_exposure.values()),
        "excluded": excluded,
        "asset_classes": _fetch_by_etf(etfs, get_asset_classes),
        "equity_holdings": _fetch_by_etf(etfs, get_equity_holdings),
        "fund_operations": _fetch_by_etf(etfs, get_fund_operations),
    }


def _fetch_by_etf(etfs: Iterable[str], fetch: Callable[[str], T]) -> dict[str, T]:
    """Fetches per-ETF data, silently omitting any ETF whose fetch fails."""
    result: dict[str, T] = {}
    for etf in etfs:
        try:
            result[etf] = fetch(etf)
        except Exception:
            continue
    return result


def _etf_usd_exposure(portfolio: list[Position], holdings: list[Holding]) -> dict[str, float]:
    """`quantity * etf_price` per ETF — the real dollar amount invested in the fund.

    Deliberately not a sum over `ExposureBySymbol`/`exposure_by_etf`: that only
    covers yfinance's top-10 holdings per ETF, which systematically
    underestimates the real position size and would silently skew every
    metric that weights by this number (asset_class, valuation,
    expense_ratio).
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


def _build_holdings(portfolio: list[Position]) -> tuple[list[Holding], list[ExcludedETF]]:
    """Builds a list[Holding] from a portfolio. Does not yet merge ETFs that repeat.

    Excludes ETFs whose data couldn't be fetched instead of dropping them
    silently, distinguishing an invalid/delisted ticker (`not_found`) from a
    transient failure (`fetch_error`).

    Example holding:
        {"Symbol": "NVDA", "Name": "NVIDIA Corp",
         "holding_percent": 0.075486995, "etf_price": 701.65,
         "sector": "Technology", "pe": 45.2, "etf": "VOO", "quantity": 10}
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
                profile = get_company_profile(symbol)

                holding: Holding = {
                    **raw_holding,
                    "sector": profile["sector"],
                    "pe": profile["pe"],
                    "etf": ticker,
                    "quantity": quantity,
                }

                all_holdings.append(holding)
        except provider.ETFNotFoundError as e:
            excluded.append({"ticker": ticker, "reason": "not_found", "detail": str(e)})
        except Exception as e:
            excluded.append({"ticker": ticker, "reason": "fetch_error", "detail": str(e)})

    return all_holdings, excluded


def _weight_by_exposure(holdings: list[Holding]) -> list[ExposureBySymbol]:
    """Groups holdings by symbol and tracks how much each ETF contributes.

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

        exposed[symbol]["total_exposure"] += dollar_exposure
        exposed[symbol]["exposure_by_etf"][etf] = (
            exposed[symbol]["exposure_by_etf"].get(etf, 0) + dollar_exposure
        )

    return list(exposed.values())
