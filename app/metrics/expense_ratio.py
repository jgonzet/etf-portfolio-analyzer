"""Supporting data, not one of the 5 narrated metrics: expense ratio by ETF
and the portfolio-weighted average. Kept in the dataset for the dashboard
table; narrated only conditionally once `overlap` narration exists (out of
scope here).
"""

from app.metrics.context import MetricContext
from app.metrics.registry import register_metric
from app.services.market_data import get_fund_operations
from app.types import ExpenseRatioByETF


@register_metric("expense_ratio")
def compute(ctx: MetricContext) -> dict:
    by_etf: list[ExpenseRatioByETF] = []

    for etf, usd_exposure in ctx["etf_usd_exposure"].items():
        try:
            raw = get_fund_operations(etf)
        except Exception:
            continue

        expense_ratio_pct = raw["expense_ratio_pct"]
        by_etf.append(
            {
                "etf": etf,
                "expense_ratio_pct": round(expense_ratio_pct, 2),
                "usd_exposure": round(usd_exposure, 2),
                "annual_cost_usd": round(usd_exposure * expense_ratio_pct / 100, 2),
            }
        )

    if not by_etf:
        raise ValueError("No se pudo obtener expense ratio para ningún ETF del portfolio")

    total_usd = sum(e["usd_exposure"] for e in by_etf)
    portfolio_weighted_avg_pct = (
        round(sum(e["usd_exposure"] * e["expense_ratio_pct"] for e in by_etf) / total_usd, 2)
        if total_usd
        else 0.0
    )

    return {
        "expense_ratio": {
            "by_etf": by_etf,
            "portfolio_weighted_avg_pct": portfolio_weighted_avg_pct,
        }
    }
