"""English prompt for the valuation profile insight."""

from app.types import PECompanyEntry


def _format_company_line(company: PECompanyEntry) -> str:
    return (
        f"- {company['symbol']} ({company['sector']}): P/E {company['pe']}, "
        f"{company['pct_of_portfolio']}% of the portfolio."
    )


def build(
    median_pe: float | None,
    weighted_pe: float | None,
    most_expensive: list[PECompanyEntry],
    cheapest: list[PECompanyEntry],
    companies_without_pe: int | None,
) -> str:
    expensive_lines = "\n".join(_format_company_line(c) for c in most_expensive)
    cheapest_lines = "\n".join(_format_company_line(c) for c in cheapest)

    return (
        "You are a financial analyst. Below is the valuation profile of the "
        "user's portfolio at the company level (P/E = how many dollars are paid "
        "for each dollar of the company's earnings: higher is more expensive / "
        "growth style, lower is cheaper / value style).\n\n"
        f"Portfolio median P/E (company level): {median_pe}.\n"
        f"Weighted average P/E (ETF level, for reference): {weighted_pe}.\n\n"
        "Most expensive companies (already sorted, with their weight in the "
        "portfolio):\n"
        f"{expensive_lines}\n\n"
        "Cheapest companies (already sorted, with their weight in the "
        "portfolio):\n"
        f"{cheapest_lines}\n\n"
        "Guidelines:\n"
        "- The median and the extremes are already calculated and sorted: do not "
        "recalculate or question those numbers.\n"
        f"- {companies_without_pe} companies have no valid P/E (common for "
        "unprofitable companies) and are already excluded from everything above. "
        "Do not mention them as missing data: it is expected.\n"
        "- If the median and the weighted average differ noticeably, say so: it "
        "means a few expensive companies are pulling the average up, while the "
        "median better reflects the majority.\n\n"
        "Your answer (3-5 sentences, in English, direct):\n"
        "1. Say whether the portfolio as a whole pays a high price (growth) or a "
        "low price (value) for its companies, using the median as the main "
        "reference.\n"
        "2. Name 1-2 specific companies that explain that result, favoring those "
        "that also carry a large weight in the portfolio (high % of the "
        "portfolio), not just the most extreme P/E."
    )
