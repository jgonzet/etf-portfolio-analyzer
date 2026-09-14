"""Of the money invested, how much is equity vs. bond/cash/preferred —
aggregated at portfolio level, weighted by real USD exposure per ETF.
"""

from typing import cast

from app.metrics.context import MetricContext
from app.metrics.registry import register_metric
from app.services.market_data import get_asset_classes
from app.types import AssetClassByETF


@register_metric("asset_class")
def compute(ctx: MetricContext) -> dict:
    by_etf: list[AssetClassByETF] = []

    for etf, usd_exposure in ctx["etf_usd_exposure"].items():
        try:
            raw = get_asset_classes(etf)
        except Exception:
            continue

        bond_usd = usd_exposure * raw["bond_pct"] / 100
        cash_usd = usd_exposure * raw["cash_pct"] / 100
        preferred_usd = usd_exposure * raw["preferred_pct"] / 100

        by_etf.append(
            {
                "etf": etf,
                "usd_exposure": round(usd_exposure, 2),
                "stock_pct": round(raw["stock_pct"], 2),
                "bond_pct": round(raw["bond_pct"], 2),
                "cash_pct": round(raw["cash_pct"], 2),
                "preferred_pct": round(raw["preferred_pct"], 2),
                "bond_usd": round(bond_usd, 2),
                "cash_usd": round(cash_usd, 2),
                "preferred_usd": round(preferred_usd, 2),
            }
        )

    if not by_etf:
        raise ValueError("No se pudo obtener asset classes para ningún ETF del portfolio")

    total_usd = sum(e["usd_exposure"] for e in by_etf)

    def _weighted_avg(field: str) -> float:
        if not total_usd:
            return 0.0
        return round(
            sum(e["usd_exposure"] * cast(dict, e)[field] for e in by_etf) / total_usd, 2
        )

    portfolio = {
        "stock_pct": _weighted_avg("stock_pct"),
        "bond_pct": _weighted_avg("bond_pct"),
        "cash_pct": _weighted_avg("cash_pct"),
        "preferred_pct": _weighted_avg("preferred_pct"),
    }

    return {
        "asset_class": {
            "portfolio": portfolio,
            "by_etf": by_etf,
            "bond_ranking": [e["etf"] for e in sorted(by_etf, key=lambda e: e["bond_usd"], reverse=True)],
            "cash_ranking": [e["etf"] for e in sorted(by_etf, key=lambda e: e["cash_usd"], reverse=True)],
            "preferred_ranking": [
                e["etf"] for e in sorted(by_etf, key=lambda e: e["preferred_usd"], reverse=True)
            ],
        }
    }
