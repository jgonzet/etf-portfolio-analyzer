"""Builds the shared `MetricContext` that every registered metric receives.

Computed once per request so metrics that share the same base data (e.g.
overlap and concentration both read `weighted`) don't recompute it.
"""

from typing import TypedDict

from app.services.market_data import get_all_holdings, weight_by_exposure
from app.types import ExcludedETF, ExposureBySymbol, Holding, Position


class MetricContext(TypedDict):
    portfolio: list[Position]
    holdings: list[Holding]
    weighted: list[ExposureBySymbol]
    etf_usd_exposure: dict[str, float]
    total_usd_exposure: float
    excluded: list[ExcludedETF]


def build_context(portfolio: list[Position]) -> MetricContext:
    holdings, excluded = get_all_holdings(portfolio)
    weighted = weight_by_exposure(holdings)
    etf_usd_exposure = _etf_usd_exposure(portfolio, holdings)

    return {
        "portfolio": portfolio,
        "holdings": holdings,
        "weighted": weighted,
        "etf_usd_exposure": etf_usd_exposure,
        "total_usd_exposure": sum(etf_usd_exposure.values()),
        "excluded": excluded,
    }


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
