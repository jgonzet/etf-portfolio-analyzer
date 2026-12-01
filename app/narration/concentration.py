"""Narration for the concentration insight (see docs/INSIGHTS.md §3).

Decides in code which level to narrate and which companies to name
(`plan_narration`) and sends that plan to the prompt of the requested
language (`app/narration/prompts/<language>/concentration.py`). The model
only phrases it: it never picks companies or decides what is worth saying.
Every number is already computed by `app/metrics/concentration.py`.
"""

from typing import Literal

from app.narration.prompts.en import concentration as en
from app.narration.prompts.es import concentration as es
from app.narration.registry import NO_DATA_ANALYSIS, register_narrator
from app.services.llm import generate_narration
from app.types import ConcentrationHolding, ConcentrationNarrationPlan, Language, LLMAnalysis

_BUILD = {"es": es.build, "en": en.build}
EXAMPLES_N = 2

_NO_FLAGGED_SUMMARY = {"es": es.NO_FLAGGED_SUMMARY, "en": en.NO_FLAGGED_SUMMARY}


def _is_flagged(holding: ConcentrationHolding) -> bool:
    return holding["portfolio_overweight_level"] != "normal" or holding["sector_overweight_level"] != "normal"


def plan_narration(holdings: list[ConcentrationHolding]) -> ConcentrationNarrationPlan | None:
    """Pick the level to narrate and up to two example companies; None when nothing is flagged.

    HIGH on either axis wins over MODERATE (MODERATE is only narrated when
    nothing is HIGH). Examples: HIGH against the portfolio first, then fewest
    ETFs (a single sale fixes it), then largest share of the portfolio.
    """
    high = [h for h in holdings if "high" in (h["portfolio_overweight_level"], h["sector_overweight_level"])]
    moderate = [h for h in holdings if _is_flagged(h) and h not in high]
    level: Literal["high", "moderate"] = "high" if high else "moderate"
    candidates = high or moderate
    if not candidates:
        return None
    ranked = sorted(
        candidates,
        key=lambda h: (h["portfolio_overweight_level"] != level, h["etf_count"], -h["pct_of_portfolio"]),
    )
    return {"level": level, "flagged_count": len(candidates), "examples": ranked[:EXAMPLES_N]}


def build_prompt(enriched: dict, language: Language) -> str:
    holdings: list[ConcentrationHolding] = enriched.get("concentration", {}).get("holdings", [])
    # Nothing flagged never reaches the model (see narrate), but the prompt is
    # still buildable for previews: it then reports zero companies and no examples.
    plan = plan_narration(holdings) or {"level": "moderate", "flagged_count": 0, "examples": []}
    return _BUILD[language](plan)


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
