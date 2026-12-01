"""Narration for the valuation profile insight (see docs/INSIGHTS.md §5).

Sends the portfolio's company-level median P/E, where it stands against the
market reference, and the companies to name to the prompt of the requested
language (`app/narration/prompts/<language>/valuation.py`). No calculation
happens here — every number is already computed by `app/metrics/valuation.py`;
this module only picks which of those companies the narration names and
labels each one against the market, so the model never decides whether a
company is cheap or expensive.

Scope is P/E only (2026-09-17 and 2026-10-03 decisions in docs/DECISIONS.md).
`pe_distribution.bins` is deliberately left out of the prompt: the bins back
the bar chart, not prose.
"""

from app.metrics.valuation import market_position
from app.narration.prompts.en import valuation as en
from app.narration.prompts.es import valuation as es
from app.narration.registry import NO_DATA_ANALYSIS, register_narrator
from app.services.llm import generate_narration
from app.types import Language, LLMAnalysis, NamedPECompany, PECompanyEntry, ValuationResult

_BUILD = {"es": es.build, "en": en.build}

NAMED_COMPANIES_PER_SIDE = 3


def _heaviest(companies: list[PECompanyEntry], n: int) -> list[PECompanyEntry]:
    return sorted(companies, key=lambda c: c["pct_of_portfolio"], reverse=True)[:n]


def select_named_companies(valuation: ValuationResult) -> list[NamedPECompany]:
    """Pick the heaviest companies of each extreme list, cheapest side first, each labeled against the market."""
    extremes = valuation["pe_extremes"]
    named: list[NamedPECompany] = []
    for side in ("cheapest", "most_expensive"):
        for company in _heaviest(extremes[side], NAMED_COMPANIES_PER_SIDE):
            named.append({"company": company, "side": side, "market_position": market_position(company["pe"])})
    return named


def build_prompt(enriched: dict, language: Language) -> str:
    valuation: ValuationResult = enriched["valuation"]
    distribution = valuation["pe_distribution"]
    return _BUILD[language](
        distribution["median_pe"],
        valuation.get("market_comparison"),
        select_named_companies(valuation),
        distribution["companies_without_pe"],
    )


@register_narrator("valuation")
def narrate(enriched: dict, language: Language) -> LLMAnalysis:
    valuation = enriched.get("valuation")
    if not valuation or valuation.get("pe_distribution", {}).get("median_pe") is None:
        return NO_DATA_ANALYSIS
    return generate_narration(build_prompt(enriched, language))
