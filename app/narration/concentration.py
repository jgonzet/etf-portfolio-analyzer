"""Narration for the concentration insight (see docs/INSIGHTS.md §3).

Sends the holdings flagged on either axis, with their already-computed
overweight levels, to the prompt of the requested language
(`app/narration/prompts/<language>/concentration.py`). No calculation
happens here — every number is already computed by
`app/metrics/concentration.py`. `etf_count` and `pct_of_sector` ride along
on each row so the prompt can apply the closed prioritization rules (favor
low `etf_count` among "high" holdings, call out when a sector's
concentration is really just one company) without the LLM computing or
looking anything up itself.
"""

from app.narration.prompts.en import concentration as en
from app.narration.prompts.es import concentration as es
from app.narration.registry import NO_DATA_ANALYSIS, register_narrator
from app.services.llm import generate_narration
from app.types import ConcentrationHolding, Language, LLMAnalysis

_BUILD = {"es": es.build, "en": en.build}
_NO_FLAGGED_SUMMARY = {"es": es.NO_FLAGGED_SUMMARY, "en": en.NO_FLAGGED_SUMMARY}


def _is_flagged(holding: ConcentrationHolding) -> bool:
    return holding["portfolio_overweight_level"] != "normal" or holding["sector_overweight_level"] != "normal"


def build_prompt(enriched: dict, language: Language) -> str:
    holdings: list[ConcentrationHolding] = enriched.get("concentration", {}).get("holdings", [])
    # "normal" rows never feed any part of the answer, and on a real portfolio
    # they are most of the ~150 holdings (see issue #32).
    flagged = [h for h in holdings if _is_flagged(h)]
    return _BUILD[language](flagged)


@register_narrator("concentration")
def narrate(enriched: dict, language: Language) -> LLMAnalysis:
    concentration = enriched.get("concentration")
    if not concentration or not concentration.get("holdings"):
        return NO_DATA_ANALYSIS
    if not any(_is_flagged(h) for h in concentration["holdings"]):
        # The answer is already known; asked about an empty list, the model
        # invents flagged companies or rambles (checked by hand on #32).
        return {"summary": _NO_FLAGGED_SUMMARY[language], "available": True}
    return generate_narration(build_prompt(enriched, language))
