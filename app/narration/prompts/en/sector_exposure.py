"""English prompt for the sector_exposure insight."""

from app.types import SectorExposure

_LEVEL_LABEL = {"high": "HIGH", "moderate": "MODERATE", "normal": "normal"}


def _format_etf_breakdown(pct_by_etf: dict[str, float]) -> str:
    """Renders which ETF(s) drive a sector's weight, most significant
    first — the data the "silent overlap" narration point needs (a sector
    fed by several ETFs at once looks diversified but isn't)."""
    ranked = sorted(pct_by_etf.items(), key=lambda kv: kv[1], reverse=True)
    if len(ranked) == 1:
        etf, _ = ranked[0]
        return f"100% through {etf}"

    top = ranked[:3]
    parts = ", ".join(f"{etf} ({pct:.2f}%)" for etf, pct in top)
    remaining = len(ranked) - len(top)
    if remaining > 0:
        parts += f", + {remaining} more ETF(s)"
    return f"through {parts}"


def _format_sector_line(sector: SectorExposure) -> str:
    breakdown = _format_etf_breakdown(sector["exposure_pct_by_etf"])
    level = _LEVEL_LABEL[sector["concentration_level"]]
    return (
        f"- {sector['sector']}: {sector['percent']}% "
        f"(${sector['total_exposure']:,.2f}), {breakdown}. Level: {level}."
    )


def build(sectors: list[SectorExposure], missing_sectors: list[str]) -> str:
    sector_lines = "\n".join(_format_sector_line(s) for s in sectors)
    missing_line = (
        ", ".join(missing_sectors)
        if missing_sectors
        else "none: the portfolio touches all 11 known sectors"
    )

    return (
        "You are a financial analyst. Below is the aggregated sector exposure of "
        "an ETF portfolio, already resolved: the sectors present with their "
        "concentration level, and the sectors where the portfolio holds nothing.\n\n"
        "Sectors present (already sorted from largest to smallest, with which ETF "
        "contributes most and whether they are flagged for over-concentration):\n"
        f"{sector_lines}\n\n"
        f"Sectors with no exposure at all: {missing_line}.\n\n"
        "Guidelines:\n"
        "- The percentages are over the visible part of the portfolio (each ETF's "
        "top 10 holdings, which is what the data provider reports), not over the "
        "total. When citing them, do not say \"of the portfolio\": say \"of the "
        "analyzed holdings\".\n"
        "- The HIGH/MODERATE levels are already calculated by comparing each "
        "sector against an even split across the sectors the user does hold: do "
        "not redo that calculation or question it.\n"
        "- Watch for silent overlap: if a sector flagged HIGH comes from more than "
        "one ETF, the diversification of \"holding several ETFs\" is more apparent "
        "than real.\n"
        "- The list of sectors with no exposure is a separate fact, not a warning "
        "of the same kind as concentration: always mention it, even if no sector "
        "is concentrated.\n\n"
        "Your answer (4-6 sentences, in English, direct and actionable):\n"
        "1. If there are HIGH or MODERATE sectors, identify them and explain the "
        "risk, HIGH ones first. If there are none, say the portfolio is in a "
        "reasonable range in terms of concentration.\n"
        "2. Mention the sectors with no exposure as a separate point: \"you have "
        "too much in Technology\" and \"you have nothing in Real Estate\" are two "
        "different observations.\n"
        "3. Suggest a general direction for diversification, without recommending "
        "specific tickers or ETFs.\n"
        "4. Do not use generic phrases like \"consult a financial advisor\"."
    )
