"""Narration for the sector_exposure insight (see docs/INSIGHTS.md §1).

Sends the portfolio's sector rows and missing sectors to the prompt of the
requested language (`app/narration/prompts/<language>/sector_exposure.py`).
No calculation happens here — every number is already computed by
`app/metrics/sector_exposure.py`.
"""

from app.narration.prompts.en import sector_exposure as en
from app.narration.prompts.es import sector_exposure as es
from app.narration.registry import NO_DATA_ANALYSIS, register_narrator
from app.services.llm import generate_narration
from app.types import Language, LLMAnalysis, SectorExposure

_BUILD = {"es": es.build, "en": en.build}


def build_prompt(enriched: dict, language: Language) -> str:
    sectors: list[SectorExposure] = enriched.get("sectors", [])
    missing_sectors: list[str] = enriched.get("missing_sectors", [])
    return _BUILD[language](sectors, missing_sectors)


@register_narrator("sector_exposure")
def narrate(enriched: dict, language: Language) -> LLMAnalysis:
    sectors = enriched.get("sectors")
    if not sectors:
        return NO_DATA_ANALYSIS
    return generate_narration(build_prompt(enriched, language))
