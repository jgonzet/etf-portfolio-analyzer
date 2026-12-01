"""Narration for the valuation profile insight (see docs/INSIGHTS.md §5).

Sends the portfolio's company-level median P/E, the ETF-level weighted P/E
as a reference, and the cheapest/most expensive companies to the prompt of
the requested language (`app/narration/prompts/<language>/valuation.py`).
No calculation happens here — every number is already computed by
`app/metrics/valuation.py`.

Scope is P/E only (2026-09-17 and 2026-10-03 decisions in docs/DECISIONS.md).
`pe_distribution.bins` is deliberately left out of the prompt: the bins back
the bar chart, not prose.
"""

from app.narration.prompts.en import valuation as en
from app.narration.prompts.es import valuation as es
from app.narration.registry import NO_DATA_ANALYSIS, register_narrator
from app.services.llm import generate_narration
from app.types import Language, LLMAnalysis, ValuationResult

_BUILD = {"es": es.build, "en": en.build}


def build_prompt(enriched: dict, language: Language) -> str:
    valuation: ValuationResult = enriched.get("valuation", {})
    distribution = valuation.get("pe_distribution", {})
    extremes = valuation.get("pe_extremes", {})
    return _BUILD[language](
        distribution.get("median_pe"),
        valuation.get("portfolio_weighted", {}).get("pe"),
        extremes.get("most_expensive", []),
        extremes.get("cheapest", []),
        distribution.get("companies_without_pe"),
    )


@register_narrator("valuation")
def narrate(enriched: dict, language: Language) -> LLMAnalysis:
    valuation = enriched.get("valuation")
    if not valuation or valuation.get("pe_distribution", {}).get("median_pe") is None:
        return NO_DATA_ANALYSIS
    return generate_narration(build_prompt(enriched, language))
