"""Narration for the asset class split insight (see docs/INSIGHTS.md §4).

Sends the portfolio's stock/bond/cash/preferred composition to the prompt
of the requested language (`app/narration/prompts/<language>/asset_class.py`).
No calculation happens here — every number is already computed by
`app/metrics/asset_class.py`.

Only the headline (always narrated) is implemented here. The
`bond_breakdown`/`cash_breakdown`/`preferred_breakdown` data is deliberately
left out — per the closed narration direction, it exists to answer a
follow-up question ("why do I have so much in bonds?"), and the app has no
mechanism yet to receive one (see issue #22). Narrating it proactively
would also go against the closed direction of stating the headline split
without judging it.
"""

from app.narration.prompts.en import asset_class as en
from app.narration.prompts.es import asset_class as es
from app.narration.registry import NO_DATA_ANALYSIS, register_narrator
from app.services.llm import generate_narration
from app.types import AssetClassPortfolio, Language, LLMAnalysis

_BUILD = {"es": es.build, "en": en.build}


def build_prompt(enriched: dict, language: Language) -> str:
    portfolio: AssetClassPortfolio = enriched.get("asset_class", {}).get("portfolio", {})
    return _BUILD[language](portfolio)


@register_narrator("asset_class")
def narrate(enriched: dict, language: Language) -> LLMAnalysis:
    asset_class = enriched.get("asset_class")
    if not asset_class or not asset_class.get("portfolio"):
        return NO_DATA_ANALYSIS
    return generate_narration(build_prompt(enriched, language))
