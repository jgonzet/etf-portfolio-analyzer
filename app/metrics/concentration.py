"""Whether a single company, summed across all ETFs, is a disproportionate
slice of the portfolio — distinct from sector exposure, which groups many
companies together.
"""

from app.metrics.context import MetricContext
from app.metrics.registry import register_metric
from app.types import ConcentrationHolding, OverweightLevel, TopHoldingChartEntry

TOP_N = 20


def _overweight_level(exposure_usd: float, fair_share_usd: float) -> OverweightLevel:
    """Compares a holding's real USD exposure to its "fair share" (universe
    total / number of distinct holdings in it, in USD — not a % ratio).
    """
    if not fair_share_usd:
        return "normal"
    ratio = exposure_usd / fair_share_usd
    if ratio >= 3:
        return "high"
    if ratio >= 2:
        return "moderate"
    return "normal"


@register_metric("concentration")
def compute(ctx: MetricContext) -> dict:
    total = ctx["total_usd_exposure"]
    rows = sorted(ctx["weighted"], key=lambda r: r["total_exposure"], reverse=True)

    portfolio_fair_share = total / len(rows) if rows else 0.0

    sector_totals: dict[str, float] = {}
    sector_counts: dict[str, int] = {}
    for row in rows:
        sector_totals[row["sector"]] = sector_totals.get(row["sector"], 0.0) + row["total_exposure"]
        sector_counts[row["sector"]] = sector_counts.get(row["sector"], 0) + 1

    holdings: list[ConcentrationHolding] = [
        {
            "symbol": row["symbol"],
            "sector": row["sector"],
            "total_exposure": round(row["total_exposure"], 2),
            "pct_of_portfolio": round((row["total_exposure"] / total * 100) if total else 0.0, 2),
            "pct_of_sector": round(
                (row["total_exposure"] / sector_totals[row["sector"]] * 100)
                if sector_totals[row["sector"]]
                else 0.0,
                2,
            ),
            "etf_count": len(row["exposure_by_etf"]),
            "exposure_by_etf": {etf: round(v, 2) for etf, v in row["exposure_by_etf"].items()},
            "portfolio_overweight_level": _overweight_level(row["total_exposure"], portfolio_fair_share),
            "sector_overweight_level": _overweight_level(
                row["total_exposure"],
                sector_totals[row["sector"]] / sector_counts[row["sector"]],
            ),
        }
        for row in rows
    ]

    top = holdings[:TOP_N]
    rest = holdings[TOP_N:]
    rest_total = sum(h["total_exposure"] for h in rest)

    top_holdings_chart_top: list[TopHoldingChartEntry] = [
        {
            "symbol": h["symbol"],
            "sector": h["sector"],
            "total_exposure": h["total_exposure"],
            "pct_of_portfolio": h["pct_of_portfolio"],
            "portfolio_overweight_level": h["portfolio_overweight_level"],
        }
        for h in top
    ]

    return {
        "concentration": {"holdings": holdings},
        "top_holdings_chart": {
            "top": top_holdings_chart_top,
            "rest": {
                "total_exposure": round(rest_total, 2),
                "pct_of_portfolio": round((rest_total / total * 100) if total else 0.0, 2),
                "count": len(rest),
            },
        },
    }
