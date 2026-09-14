"""Whether a single company, summed across all ETFs, is a disproportionate
slice of the portfolio — distinct from sector exposure, which groups many
companies together.
"""

from app.metrics.context import MetricContext
from app.metrics.registry import register_metric
from app.types import ConcentrationHolding, TopHoldingChartEntry

TOP_N = 20


@register_metric("concentration")
def compute(ctx: MetricContext) -> dict:
    total = ctx["total_usd_exposure"]
    rows = sorted(ctx["weighted"], key=lambda r: r["total_exposure"], reverse=True)

    holdings: list[ConcentrationHolding] = [
        {
            "symbol": row["symbol"],
            "sector": row["sector"],
            "total_exposure": round(row["total_exposure"], 2),
            "pct_of_portfolio": round((row["total_exposure"] / total * 100) if total else 0.0, 2),
            "etf_count": len(row["exposure_by_etf"]),
            "exposure_by_etf": {etf: round(v, 2) for etf, v in row["exposure_by_etf"].items()},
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
        }
        for h in top
    ]

    return {
        "concentration": {"holdings": holdings, "threshold_pct": None},
        "top_holdings_chart": {
            "top": top_holdings_chart_top,
            "rest": {
                "total_exposure": round(rest_total, 2),
                "pct_of_portfolio": round((rest_total / total * 100) if total else 0.0, 2),
                "count": len(rest),
            },
        },
    }
