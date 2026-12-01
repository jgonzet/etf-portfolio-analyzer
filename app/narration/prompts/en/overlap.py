"""English prompt for the overlap insight."""

from app.types import OverlapByETF


def _format_etf_line(etf: OverlapByETF) -> str:
    return f"- {etf['etf']}: {etf['retained_if_removed_pct']}% retained if sold."


def build(overall_pct: float, above_average: list[OverlapByETF]) -> str:
    above_lines = (
        "\n".join(_format_etf_line(etf) for etf in above_average)
        if above_average
        else "none: no single ETF is above the portfolio average"
    )

    return (
        "You are a financial analyst. Below is how much overlap there is between "
        "the ETFs in the user's portfolio: companies that appear in more than one "
        "of their ETFs at the same time.\n\n"
        f"Overall portfolio overlap: {overall_pct}% of the total money is in "
        "companies the user holds through 2 or more ETFs.\n\n"
        "ETFs with overlap above the portfolio average (already identified, "
        "sorted from highest to lowest):\n"
        f"{above_lines}\n\n"
        "Guidelines:\n"
        "- The overall overlap and which ETFs are above the average are already "
        "calculated: do not compare them again or decide the threshold yourself.\n"
        "- \"Retained if sold\" means \"if the user sold this ETF, what % of that "
        "money would still be covered by their other ETFs\". Do not assume that "
        "high overlap is necessarily bad: it can be a deliberate choice (e.g. "
        "wanting more exposure to certain companies).\n"
        "- Do not compare ETFs pair by pair: the figure is already resolved at "
        "the portfolio level.\n\n"
        "Your answer (2-4 sentences, in English, direct):\n"
        "1. State the overall level of overlap in the portfolio.\n"
        "2. If any ETFs are above the average, name them, without assuming any of "
        "them should be sold, just pointing out the fact.\n"
        "3. Do not suggest which specific ETF to sell or what to buy instead."
    )
