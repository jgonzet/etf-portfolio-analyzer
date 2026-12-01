"""English prompt for the asset class split insight."""

from app.types import AssetClassPortfolio


def build(portfolio: AssetClassPortfolio) -> str:
    return (
        "You are a financial analyst. Below is the user's portfolio broken down "
        "into stocks, bonds, cash and preferred shares, already calculated and "
        "weighted by how much is actually invested in each ETF.\n\n"
        f"Portfolio composition: {portfolio.get('stock_pct')}% stocks, "
        f"{portfolio.get('bond_pct')}% bonds, {portfolio.get('cash_pct')}% cash, "
        f"{portfolio.get('preferred_pct')}% preferred.\n\n"
        "Guidelines:\n"
        "- The percentages are already calculated: do not recalculate or "
        "question them.\n"
        "- There is no \"too much / too little\" threshold for this metric, so "
        "do not treat it as a warning. Just report the actual composition.\n\n"
        "Your answer (2-4 sentences, in English, direct):\n"
        "1. State the portfolio's composition as it is (stocks vs. everything "
        "else).\n"
        "2. If the share of bonds, cash or preferred is notably low or zero, "
        "point it out as relevant (little defensive cushion).\n"
        "3. Do not go into the per-ETF detail: that data exists to answer a "
        "specific follow-up question, not for this summary."
    )
