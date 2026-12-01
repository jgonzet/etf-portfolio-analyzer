"""Which ETFs are buying the same underlying companies, and how much of each
ETF's exposure would still be covered by the others if it were sold.
"""

from app.metrics.context import MetricContext
from app.metrics.registry import register_metric
from app.types import OverlapByETF, SharedHolding


@register_metric("overlap")
def compute(ctx: MetricContext) -> dict:
    weighted = ctx["weighted"]
    total_usd = ctx["total_usd_exposure"]

    shared_holdings: list[SharedHolding] = [
        {
            "symbol": row["symbol"],
            "sector": row["sector"],
            "total_exposure": round(row["total_exposure"], 2),
            "exposure_by_etf": {etf: round(v, 2) for etf, v in row["exposure_by_etf"].items()},
            "exposure_pct_by_etf": {
                etf: round((v / row["total_exposure"] * 100) if row["total_exposure"] else 0.0, 2)
                for etf, v in row["exposure_by_etf"].items()
            },
        }
        for row in weighted
        if len(row["exposure_by_etf"]) >= 2
    ]
    shared_holdings.sort(key=lambda h: h["total_exposure"], reverse=True)

    shared_total = sum(h["total_exposure"] for h in shared_holdings)
    overall_overlap_pct = round((shared_total / total_usd * 100) if total_usd else 0.0, 2)

    # For each ETF, sum across its holdings the portion of its own stake in a
    # symbol that's "backed up" by the other ETFs also holding that symbol.
    retained_usd: dict[str, float] = {etf: 0.0 for etf in ctx["etf_usd_exposure"]}
    for row in weighted:
        for etf, contribution in row["exposure_by_etf"].items():
            covered_by_others = row["total_exposure"] - contribution
            retained_usd[etf] = retained_usd.get(etf, 0.0) + min(contribution, covered_by_others)

    overlap_by_etf: list[OverlapByETF] = []
    for etf, usd_exposure in ctx["etf_usd_exposure"].items():
        retained_pct = (retained_usd.get(etf, 0.0) / usd_exposure * 100) if usd_exposure else 0.0
        overlap_by_etf.append(
            {
                "etf": etf,
                "retained_if_removed_pct": round(retained_pct, 2),
                "retained_if_removed_usd": round(retained_usd.get(etf, 0.0), 2),
                "above_portfolio_average": retained_pct > overall_overlap_pct,
            }
        )
    overlap_by_etf.sort(key=lambda e: e["retained_if_removed_pct"], reverse=True)

    return {
        "overlap": {"shared_holdings": shared_holdings, "overall_overlap_pct": overall_overlap_pct},
        "overlap_by_etf": overlap_by_etf,
    }
