"""Narration for the overlap insight (see docs/INSIGHTS.md §2).

Sends the portfolio's overall overlap percentage and the ETFs whose
retained-if-removed coverage sits above that baseline to the prompt of the
requested language (`app/narration/prompts/<language>/overlap.py`). No
calculation happens here — every number is already computed by
`app/metrics/overlap.py`. `shared_holdings` backs the per-holding chart, not
prose (per the closed narration direction), so it never reaches the prompt.
"""

from app.narration.prompts.en import overlap as en
from app.narration.prompts.es import overlap as es
from app.narration.registry import NO_DATA_ANALYSIS, register_narrator
from app.services.llm import generate_narration
from app.types import Language, LLMAnalysis, OverlapByETF

_BUILD = {"es": es.build, "en": en.build}


def build_prompt(enriched: dict, language: Language) -> str:
    overlap = enriched.get("overlap", {})
    overlap_by_etf: list[OverlapByETF] = enriched.get("overlap_by_etf", [])
    overall_pct = overlap.get("overall_overlap_pct", 0.0)
    above_average = [etf for etf in overlap_by_etf if etf["above_portfolio_average"]]
    return _BUILD[language](overall_pct, above_average)


@register_narrator("overlap")
def narrate(enriched: dict, language: Language) -> LLMAnalysis:
    overlap = enriched.get("overlap")
    if overlap is None:
        return NO_DATA_ANALYSIS
    return generate_narration(build_prompt(enriched, language))
