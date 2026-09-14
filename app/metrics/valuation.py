"""Whether the portfolio pays a premium (growth) or trades cheap relative to
underlying earnings (value), and whether any ETF is a style outlier.
"""

from typing import cast

from app.metrics.context import MetricContext
from app.metrics.registry import register_metric
from app.services.market_data import get_equity_holdings
from app.types import ValuationByETF, ValuationSpreadMetric

METRICS = ("pe", "pb", "ps", "pcf")


def _value(row: ValuationByETF, metric: str) -> float:
    return cast(float, cast(dict, row)[metric])


@register_metric("valuation")
def compute(ctx: MetricContext) -> dict:
    by_etf: list[ValuationByETF] = []

    for etf, usd_exposure in ctx["etf_usd_exposure"].items():
        try:
            raw = get_equity_holdings(etf)
        except Exception:
            continue

        by_etf.append(
            {
                "etf": etf,
                "pe": round(raw["pe"], 2),
                "pb": round(raw["pb"], 2),
                "ps": round(raw["ps"], 2),
                "pcf": round(raw["pcf"], 2),
                "usd_exposure": round(usd_exposure, 2),
            }
        )

    if not by_etf:
        raise ValueError("No se pudo obtener valuation para ningún ETF del portfolio")

    total_usd = sum(e["usd_exposure"] for e in by_etf)
    portfolio_weighted = {
        metric: (
            round(sum(e["usd_exposure"] * _value(e, metric) for e in by_etf) / total_usd, 2)
            if total_usd
            else 0.0
        )
        for metric in METRICS
    }

    spread: dict[str, ValuationSpreadMetric] = {}
    for metric in METRICS:
        min_row = min(by_etf, key=lambda e: _value(e, metric))
        max_row = max(by_etf, key=lambda e: _value(e, metric))
        spread[metric] = {
            "min": {"etf": min_row["etf"], "value": _value(min_row, metric)},
            "max": {"etf": max_row["etf"], "value": _value(max_row, metric)},
            "delta": round(_value(max_row, metric) - _value(min_row, metric), 2),
        }

    return {
        "valuation": {
            "by_etf": by_etf,
            "portfolio_weighted": portfolio_weighted,
            "spread": spread,
        }
    }
