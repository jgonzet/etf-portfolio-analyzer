"""English prompt for the overlap insight."""

from app.types import OverlapByETF


def _format_etf_line(etf: OverlapByETF) -> str:
    return f"- {etf['etf']}: {etf['retained_if_removed_pct']}% retained if sold."


def build(overall_pct: float, above_average: list[OverlapByETF]) -> str:
    if above_average:
        above_block = (
            "ETFs with overlap above the portfolio average (already identified, "
            "sorted from highest to lowest):\n"
            + "\n".join(_format_etf_line(etf) for etf in above_average)
            + "\n\n"
        )
        etf_step = (
            "2. Name the ETFs listed above, in that order, as the ones with the most "
            "overlap, without assuming any of them should be sold, just pointing out "
            "the fact.\n"
        )
    else:
        above_block = ""
        etf_step = "2. Say that no ETF stands out above the portfolio average.\n"

    return (
        "You are a financial analyst. Below is how much overlap there is between "
        "the ETFs in the user's portfolio: companies that appear in more than one "
        "of their ETFs at the same time.\n\n"
        f"Overall portfolio overlap: {overall_pct}% of the total money is in "
        "companies the user holds through 2 or more ETFs.\n\n"
        f"{above_block}"
        "Guidelines:\n"
        "- The percentages and which ETFs are above the average are already "
        "calculated: cite them as given. Do not recalculate or add them up, and "
        "do not decide a threshold yourself.\n"
        "- \"Retained if sold\" means \"if the user sold this ETF, what % of that "
        "money would still be covered by their other ETFs\".\n"
        "- Do not describe the overlap as high, low, good or bad: it can be a "
        "deliberate choice (e.g. wanting more exposure to certain companies).\n"
        "- Do not compare ETFs pair by pair: the figure is already resolved at "
        "the portfolio level.\n\n"
        "Your answer (2-3 sentences, in English, direct):\n"
        "1. State the overall overlap percentage of the portfolio, as given.\n"
        f"{etf_step}"
        "3. Do not suggest which specific ETF to sell or what to buy instead."
    )
