from app.metrics.context import MetricContext
from app.metrics.registry import register_metric
from app.types import ExposureBySymbol, SectorAccumulator, SectorExposure

# Visible on purpose: tune this while iterating on the LLM analysis without
# hunting through the codebase for it.
CONCENTRATION_THRESHOLD_PERCENT = 35.0


@register_metric("sectors")
def compute(ctx: MetricContext) -> dict:
    return {"sectors": _group_by_sector(ctx["weighted"])}


def _group_by_sector(weighted: list[ExposureBySymbol]) -> list[SectorExposure]:
    """Aggregates per-symbol exposure into per-sector totals, with each sector's share of the portfolio.

    Example:
        {"sector": "Technology", "total_exposure": 1101.44, "percent": 62.5,
         "exposure_by_etf": {"VOO": 815.55, "QQQ": 285.89}, "is_concentrated": True}
    """
    total = sum(h["total_exposure"] for h in weighted)
    sectors: dict[str, SectorAccumulator] = {}

    for holding in weighted:
        sector = holding["sector"]

        if sector not in sectors:
            sectors[sector] = {
                "sector": sector,
                "total_exposure": 0,
                "exposure_by_etf": {}
            }

        sectors[sector]["total_exposure"] += holding["total_exposure"]

        for etf, amount in holding["exposure_by_etf"].items():
            sectors[sector]["exposure_by_etf"][etf] = (
                sectors[sector]["exposure_by_etf"].get(etf, 0) + amount
            )

    return [
        {
            "sector": data["sector"],
            "total_exposure": round(data["total_exposure"], 2),
            "percent": round((data["total_exposure"] / total) * 100, 2) if total else 0.0,
            "exposure_by_etf": {
                etf: round(amount, 2)
                for etf, amount in data["exposure_by_etf"].items()
            },
            "is_concentrated": (
                (data["total_exposure"] / total * 100) > CONCENTRATION_THRESHOLD_PERCENT
                if total
                else False
            ),
        }
        for data in sectors.values()
    ]
