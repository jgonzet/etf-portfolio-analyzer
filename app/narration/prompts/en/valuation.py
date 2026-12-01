"""English prompt for the valuation profile insight."""

from app.types import MarketComparison, NamedPECompany

_POSITION_TEXT = {
    "below": "below the market: the portfolio pays less than the market for its companies (value tilt)",
    "in_line": "in line with the market: the portfolio pays roughly what the market pays for its companies",
    "above": "above the market: the portfolio pays more than the market for its companies (growth tilt)",
}
_SIDE_TEXT = {"cheapest": "among the cheapest in the portfolio", "most_expensive": "among the most expensive in the portfolio"}
_COMPANY_MARKET_TEXT = {
    "below": "also cheap against the global market",
    "in_line": "in line with the global market",
    "above": "also expensive against the global market",
}


def _format_company_line(named: NamedPECompany) -> str:
    company = named["company"]
    return (
        f"- {company['symbol']} ({company['sector']}): P/E {company['pe']}, "
        f"{company['pct_of_portfolio']}% of the portfolio, {_SIDE_TEXT[named['side']]}, {_COMPANY_MARKET_TEXT[named['market_position']]}."
    )


def build(
    median_pe: float | None,
    comparison: MarketComparison | None,
    named_companies: list[NamedPECompany],
    companies_without_pe: int | None,
) -> str:
    company_lines = "\n".join(_format_company_line(n) for n in named_companies)
    comparison_line = (
        f"Compared with the market reference P/E of {comparison['reference_pe']} "
        f"({comparison['reference_source']}), the median is {_POSITION_TEXT[comparison['position']]}.\n\n"
        if comparison
        else ""
    )

    return (
        "You are a financial analyst. Below is the valuation profile of the "
        "user's portfolio at the company level (P/E = how many dollars are paid "
        "for each dollar of the company's earnings: higher is more expensive, "
        "lower is cheaper).\n\n"
        f"Portfolio median P/E (company level): {median_pe}.\n"
        f"{comparison_line}"
        "Companies to name (already chosen, cheapest first, each with its two labels):\n"
        f"{company_lines}\n\n"
        "Guidelines:\n"
        "- Every number and every label (cheap, expensive, below or above the "
        "market) is already calculated: state them as given. Do not recalculate, "
        "add up or compare numbers yourself.\n"
        "- Do not describe a company as expensive if its labels say it is cheap, "
        "or the other way round.\n"
        f"- {companies_without_pe} companies have no valid P/E (common for "
        "unprofitable companies) and are already excluded from everything above. "
        "Do not mention them as missing data: it is expected.\n\n"
        "Your answer (4-5 sentences, in English, direct):\n"
        "1. Say where the portfolio stands against the market, using the median "
        "and the comparison above.\n"
        "2. Name the cheapest companies listed above, then the most expensive ones, "
        "each with both of its labels (within the portfolio and against the global market)."
    )
