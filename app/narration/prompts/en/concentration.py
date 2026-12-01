"""English prompt for the concentration insight."""

from app.types import ConcentrationHolding

_LEVEL_LABEL = {"high": "HIGH", "moderate": "MODERATE", "normal": "normal"}

NO_FLAGGED_SUMMARY = (
    "No company is flagged with HIGH or MODERATE overexposure: none of them carries "
    "a disproportionate weight in the portfolio or within its sector."
)
"""The answer when nothing is flagged, given without calling the model."""


def _format_holding_line(holding: ConcentrationHolding) -> str:
    etfs = ", ".join(sorted(holding["exposure_by_etf"]))
    portfolio_level = _LEVEL_LABEL[holding["portfolio_overweight_level"]]
    sector_level = _LEVEL_LABEL[holding["sector_overweight_level"]]
    return (
        f"- {holding['symbol']} ({holding['sector']}): ${holding['total_exposure']:,.2f}, "
        f"{holding['pct_of_portfolio']}% of the portfolio, {holding['pct_of_sector']}% of its sector, "
        f"{holding['etf_count']} ETF(s) ({etfs}). Overexposure vs. portfolio: {portfolio_level}. "
        f"Overexposure vs. sector: {sector_level}."
    )


def build(flagged: list[ConcentrationHolding]) -> str:
    holding_lines = "\n".join(_format_holding_line(h) for h in flagged)

    return (
        "You are a financial analyst. Below are the companies (holdings) in the "
        "user's portfolio flagged with HIGH or MODERATE overexposure (the rest are "
        "not listed), adding up what each of their ETFs contributes. The "
        "overexposure analysis is already done in Python: you do not need to "
        "calculate it again.\n\n"
        "Flagged companies (company: sector, exposure in USD, % of the portfolio, "
        "% of its sector, how many ETFs it appears in, overexposure level vs. the "
        "portfolio, overexposure level vs. its sector):\n"
        f"{holding_lines}\n\n"
        "Guidelines:\n"
        "- HIGH and MODERATE are already calculated by comparing the actual money "
        "invested in each company against an expected even split (100% divided by "
        "the number of companies in the portfolio, or in its sector). Do not "
        "question or recalculate that criterion; take it as given.\n"
        "- Focus on the companies flagged HIGH. If there are several, favor those "
        "that appear in few ETFs: those can be fixed with a single sale.\n"
        "- If a company has a high % of its sector and also HIGH or MODERATE "
        "overexposure vs. its sector, point out that the concentration of that "
        "sector comes mainly from it.\n"
        "- Do not list every company one by one: summarize the overall picture and "
        "give 1-2 concrete examples at most.\n"
        "- Do not use generic phrases like \"consult a financial advisor\".\n\n"
        "Your answer (3-5 sentences, in English, direct and actionable):\n"
        "1. If there are companies flagged HIGH, identify them and explain the "
        "risk they represent. If there are none, say there is no relevant "
        "overexposure at the company level.\n"
        "2. Where relevant, point out whether that overexposure comes with a "
        "strong sector concentration (see above).\n"
        "3. Suggest a concrete course of action (e.g. reduce the position in X), "
        "without suggesting specific replacement tickers or ETFs."
    )
