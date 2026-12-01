"""Narration for the sector_exposure insight (see docs/INSIGHTS.md §1).

Decides in code which points the narration makes (`plan_narration`) and sends
that plan, with the sector rows, to the prompt of the requested language
(`app/narration/prompts/<language>/sector_exposure.py`). The model only
phrases the points it is given: it never decides whether a sector is
concentrated, missing or fed by several ETFs. Every number is already computed
by `app/metrics/sector_exposure.py`.
"""

from app.narration.prompts.en import sector_exposure as en
from app.narration.prompts.es import sector_exposure as es
from app.narration.registry import NO_DATA_ANALYSIS, register_narrator
from app.services.llm import generate_narration
from app.types import NO_SECTOR, Language, LLMAnalysis, SectorExposure, SectorNarrationPlan, SilentOverlapSector

_BUILD = {"es": es.build, "en": en.build}

DIVERSIFY_LOWEST_N = 3


def plan_narration(sectors: list[SectorExposure], missing_sectors: list[str]) -> SectorNarrationPlan:
    """Decide which points the narration makes, from the sector rows and the missing sectors.

    The diversification direction is only set when there is something to fix
    (a HIGH/MODERATE sector or a missing one): the missing sectors plus the
    lowest-weight real sectors, never the `NO_SECTOR` placeholders.
    """
    high = [s["sector"] for s in sectors if s["concentration_level"] == "high"]
    moderate = [s["sector"] for s in sectors if s["concentration_level"] == "moderate"]
    silent_overlap: list[SilentOverlapSector] = [
        {"sector": s["sector"], "etf_count": len(s["exposure_pct_by_etf"])}
        for s in sectors
        if s["concentration_level"] == "high" and len(s["exposure_pct_by_etf"]) > 1
    ]

    diversify_toward: list[str] = []
    if high or moderate or missing_sectors:
        flagged = set(high) | set(moderate)
        candidates = [s for s in sectors if s["sector"] not in NO_SECTOR and s["sector"] not in flagged]
        lowest = sorted(candidates, key=lambda s: s["percent"])[:DIVERSIFY_LOWEST_N]
        diversify_toward = list(missing_sectors) + [s["sector"] for s in lowest]

    return {
        "high": high,
        "moderate": moderate,
        "silent_overlap": silent_overlap,
        "missing": list(missing_sectors),
        "diversify_toward": diversify_toward,
    }


def build_prompt(enriched: dict, language: Language) -> str:
    sectors: list[SectorExposure] = enriched.get("sectors", [])
    missing_sectors: list[str] = enriched.get("missing_sectors", [])
    return _BUILD[language](sectors, plan_narration(sectors, missing_sectors))


@register_narrator("sector_exposure")
def narrate(enriched: dict, language: Language) -> LLMAnalysis:
    sectors = enriched.get("sectors")
    if not sectors:
        return NO_DATA_ANALYSIS
    return generate_narration(build_prompt(enriched, language))
