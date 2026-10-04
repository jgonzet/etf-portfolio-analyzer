"""Whether a single company, summed across all ETFs, is a disproportionate
slice of the portfolio — distinct from sector exposure, which groups many
companies together.
"""

from app.metrics.context import MetricContext
from app.metrics.levels import overweight_level
from app.metrics.registry import register_metric
from app.types import NO_SECTOR, ConcentrationHolding, TopHoldingChartEntry

TOP_N = 20

# Holding-level fair-share multipliers; sector_exposure.py uses stricter ones
# (fewer sectors than holdings). Named so they can be retuned in one place.
HOLDING_MODERATE_MULTIPLIER = 2.0
HOLDING_HIGH_MULTIPLIER = 3.0


@register_metric("concentration")
def compute(ctx: MetricContext) -> dict:
    total = ctx["total_usd_exposure"]
    rows = sorted(ctx["weighted"], key=lambda r: r["total_exposure"], reverse=True)

    # fair share: total split evenly across the distinct holdings (in USD, not a % ratio)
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
            "portfolio_overweight_level": overweight_level(
                row["total_exposure"], portfolio_fair_share, HOLDING_MODERATE_MULTIPLIER, HOLDING_HIGH_MULTIPLIER
            ),
            # "Unknown"/"Unavailable" group unrelated companies, not a sector: there is nothing to compare against (#30).
            "sector_overweight_level": "normal"
            if row["sector"] in NO_SECTOR
            else overweight_level(
                row["total_exposure"],
                sector_totals[row["sector"]] / sector_counts[row["sector"]],
                HOLDING_MODERATE_MULTIPLIER,
                HOLDING_HIGH_MULTIPLIER,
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
