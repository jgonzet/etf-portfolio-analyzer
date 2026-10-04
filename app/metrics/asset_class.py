"""Of the money invested, how much is equity vs. bond/cash/preferred —
aggregated at portfolio level, weighted by real USD exposure per ETF.
"""

from typing import Literal, cast

from app.metrics.context import MetricContext
from app.metrics.registry import MetricUnavailableError, register_metric
from app.types import AssetClassByETF, AssetClassCategoryBreakdown, AssetClassCategoryEntry

CATEGORY_TOP_N = 5


@register_metric("asset_class")
def compute(ctx: MetricContext) -> dict:
    by_etf: list[AssetClassByETF] = []

    for etf, usd_exposure in ctx["etf_usd_exposure"].items():
        raw = ctx["asset_classes"].get(etf)
        if raw is None:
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
        raise MetricUnavailableError("Could not fetch asset classes for any ETF in the portfolio")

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
            "bond_breakdown": _category_breakdown(by_etf, "bond_usd"),
            "cash_breakdown": _category_breakdown(by_etf, "cash_usd"),
            "preferred_breakdown": _category_breakdown(by_etf, "preferred_usd"),
        }
    }


def _category_breakdown(
    by_etf: list[AssetClassByETF], usd_field: Literal["bond_usd", "cash_usd", "preferred_usd"]
) -> AssetClassCategoryBreakdown:
    """Top `CATEGORY_TOP_N` ETFs by `usd_field` + everyone else grouped, both
    with their share of that category's total — so narration can answer "why
    do I have so much in bonds" without looking anything up in `by_etf`.
    """
    rows = sorted(by_etf, key=lambda e: cast(dict, e)[usd_field], reverse=True)
    category_total = sum(cast(dict, e)[usd_field] for e in rows)

    def _pct(usd: float) -> float:
        return round((usd / category_total * 100) if category_total else 0.0, 2)

    top = rows[:CATEGORY_TOP_N]
    rest = rows[CATEGORY_TOP_N:]
    rest_usd = round(sum(cast(dict, e)[usd_field] for e in rest), 2)

    top_entries: list[AssetClassCategoryEntry] = [
        {"etf": e["etf"], "usd": cast(dict, e)[usd_field], "pct_of_category": _pct(cast(dict, e)[usd_field])}
        for e in top
    ]

    return {
        "top": top_entries,
        "rest": {"usd": rest_usd, "pct_of_category": _pct(rest_usd), "count": len(rest)},
    }
