from app.metrics.context import MetricContext
from app.metrics.levels import overweight_level
from app.metrics.registry import register_metric
from app.types import NO_SECTOR, ExposureBySymbol, SectorAccumulator, SectorExposure

# Sector-level fair-share multipliers, deliberately stricter than
# concentration.py's holding-level ones (2x/3x): there are at most 11 possible
# sectors (vs. potentially hundreds of holdings), so a smaller deviation
# from an even split across the sectors actually present is already a
# meaningful signal. Named constants so they're easy to retune without
# hunting through the function body — a starting point, not a final call
# (see docs/INSIGHTS.md).
SECTOR_MODERATE_MULTIPLIER = 1.5
SECTOR_HIGH_MULTIPLIER = 2.0

KNOWN_SECTORS = (
    "Basic Materials",
    "Communication Services",
    "Consumer Cyclical",
    "Consumer Defensive",
    "Energy",
    "Financial Services",
    "Healthcare",
    "Industrials",
    "Real Estate",
    "Technology",
    "Utilities",
)
"""The project's own reference list of sector names, used to detect sectors
the portfolio has zero exposure to (`missing_sectors`). Copied — not
imported live — from yfinance's own taxonomy (`yfinance.const.
SECTOR_INDUSTY_MAPPING` keys, confirmed against yfinance 1.3.0), so a
library upgrade restructuring that internal module can't silently change
this list out from under us. Lives here, not in `market_data_provider.py`:
this is insight-specific reference data for sector_exposure's own
calculation (same reasoning as the multipliers above), not a live API call
that belongs in the yfinance-isolation layer. The
placeholders in `NO_SECTOR` (`Unknown` from the provider, `Unavailable` from a
failed lookup) are deliberately not among these 11 — they can still show up in
`sectors`, but don't count toward "covered" or "missing" here.
"""


@register_metric("sectors")
def compute(ctx: MetricContext) -> dict:
    sectors = _group_by_sector(ctx["weighted"])
    present = {s["sector"] for s in sectors}
    missing_sectors = [s for s in KNOWN_SECTORS if s not in present]
    return {"sectors": sectors, "missing_sectors": missing_sectors}


def _group_by_sector(weighted: list[ExposureBySymbol]) -> list[SectorExposure]:
    """Aggregates per-symbol exposure into per-sector totals, sorted by
    `percent` descending (was previously left to the frontend to sort).

    Example:
        {"sector": "Technology", "total_exposure": 1101.44, "percent": 62.5,
         "exposure_by_etf": {"VOO": 815.55, "QQQ": 285.89},
         "exposure_pct_by_etf": {"VOO": 74.05, "QQQ": 25.95},
         "concentration_level": "high"}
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

    # fair share: total split evenly across the real sectors present here, not the 11 known ones.
    # The placeholders in NO_SECTOR are not sectors: they take no slot and are never flagged (#30).
    real_sector_count = sum(1 for name in sectors if name not in NO_SECTOR)
    fair_share = total / real_sector_count if real_sector_count else 0.0

    result: list[SectorExposure] = [
        {
            "sector": data["sector"],
            "total_exposure": round(data["total_exposure"], 2),
            "percent": round((data["total_exposure"] / total) * 100, 2) if total else 0.0,
            "exposure_by_etf": {
                etf: round(amount, 2)
                for etf, amount in data["exposure_by_etf"].items()
            },
            "exposure_pct_by_etf": {
                etf: round((amount / data["total_exposure"] * 100) if data["total_exposure"] else 0.0, 2)
                for etf, amount in data["exposure_by_etf"].items()
            },
            "concentration_level": "normal"
            if data["sector"] in NO_SECTOR
            else overweight_level(
                data["total_exposure"], fair_share, SECTOR_MODERATE_MULTIPLIER, SECTOR_HIGH_MULTIPLIER
            ),
        }
        for data in sectors.values()
    ]
    result.sort(key=lambda s: s["percent"], reverse=True)
    return result
