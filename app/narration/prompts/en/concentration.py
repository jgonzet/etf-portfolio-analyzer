"""English prompt for the concentration insight."""

from app.types import ConcentrationHolding, ConcentrationNarrationPlan

_LEVEL_LABEL = {"high": "HIGH", "moderate": "MODERATE"}

NO_FLAGGED_SUMMARY = (
    "No company is flagged with HIGH or MODERATE overexposure: none of them carries "
    "a disproportionate weight in the portfolio or within its sector."
)
"""The answer when nothing is flagged, given without calling the model."""


def _format_example(holding: ConcentrationHolding) -> str:
    etfs = ", ".join(sorted(holding["exposure_by_etf"]))
    line = (
        f"- {holding['symbol']} ({holding['sector']}): {holding['pct_of_portfolio']}% of the portfolio, "
        f"{holding['pct_of_sector']}% of its sector, in {holding['etf_count']} ETF(s) ({etfs})."
    )
    if holding["sector_overweight_level"] != "normal":
        line += f" The concentration of {holding['sector']} comes largely from this company."
    if holding["etf_count"] == 1:
        line += f" It can be fixed by reducing the position in {etfs}."
    else:
        line += (
            f" It is in {holding['etf_count']} ETFs: a structural pattern, not something "
            "a single sale fixes."
        )
    return line


def build(plan: ConcentrationNarrationPlan) -> str:
    level = _LEVEL_LABEL[plan["level"]]
    example_lines = "\n".join(_format_example(h) for h in plan["examples"])

    return (
        "You are a financial analyst. Below is the result of the company-level "
        "overexposure analysis of the user's portfolio, already resolved: how many "
        "companies are flagged and which ones to name as examples.\n\n"
        f"Companies with {level} overexposure (in the portfolio or within their sector): "
        f"{plan['flagged_count']}.\n\n"
        "Examples to name (already chosen and sorted, each with what to say about it):\n"
        f"{example_lines}\n\n"
        "Guidelines:\n"
        f"- The {level} level is already calculated by comparing the money in each "
        "company against an even split: do not question or recalculate it.\n"
        "- Cite the numbers as given. Do not add percentages together or compute new ones.\n"
        "- Do not name companies other than the listed examples.\n\n"
        "Your answer (3-5 sentences, in English, direct and actionable):\n"
        f"1. Say how many companies have {level} overexposure and name the examples, "
        "in that order, with their percentages.\n"
        "2. For each example, state what its line says (which sector's concentration "
        "it drives, and whether a single sale fixes it or it is a structural pattern).\n"
        "3. Do not suggest replacement tickers or ETFs, or generic phrases like "
        "\"consult a financial advisor\"."
    )
