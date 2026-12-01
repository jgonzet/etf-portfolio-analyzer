"""English prompt for the sector_exposure insight."""

from app.types import SectorExposure, SectorNarrationPlan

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


def _join(names: list[str]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def _points(plan: SectorNarrationPlan) -> list[str]:
    """The points to make, in order: only the ones whose case applies."""
    points: list[str] = []
    # One point per sector: listing them together invites the model to add them up.
    for sector in plan["high"]:
        points.append(f"{sector} is at HIGH level: say so and explain the concentration risk.")
    for sector in plan["moderate"]:
        points.append(f"{sector} is at MODERATE level: say so.")
    if not plan["high"] and not plan["moderate"]:
        points.append("No sector is over-concentrated: say the portfolio is in a reasonable range in terms of concentration.")
    for item in plan["silent_overlap"]:
        points.append(
            f"{item['sector']} comes through {item['etf_count']} different ETFs: say that holding several "
            "ETFs does not diversify it, because they all add to the same sector."
        )
    if plan["missing"]:
        points.append(
            f"The portfolio holds nothing in {_join(plan['missing'])}: mention it as a separate fact, "
            "not as a concentration warning."
        )
    if plan["diversify_toward"]:
        points.append(
            f"Suggest diversifying toward {_join(plan['diversify_toward'])}, as a general direction, "
            "without recommending specific tickers or ETFs."
        )
    return points


def build(sectors: list[SectorExposure], plan: SectorNarrationPlan) -> str:
    sector_lines = "\n".join(_format_sector_line(s) for s in sectors)
    point_lines = "\n".join(f"{i}. {p}" for i, p in enumerate(_points(plan), start=1))

    return (
        "You are a financial analyst. Below is the aggregated sector exposure of "
        "an ETF portfolio, already resolved: the sectors present with their "
        "concentration level, and the points your answer must make.\n\n"
        "Sectors present (already sorted from largest to smallest, with which ETF "
        "contributes most and their concentration level):\n"
        f"{sector_lines}\n\n"
        "Guidelines:\n"
        "- The percentages are over the visible part of the portfolio (each ETF's "
        "top 10 holdings, which is what the data provider reports), not over the "
        "total. When citing them, do not say \"of the portfolio\": say \"of the "
        "analyzed holdings\".\n"
        "- Cite each percentage exactly as given. Do not add percentages together "
        "or compute new ones.\n"
        "- The levels and the points below are already decided: do not question "
        "them, and do not add points that are not listed.\n\n"
        "Points to make, in this order (one or two sentences each, in English, "
        "direct and actionable):\n"
        f"{point_lines}\n\n"
        "Do not use generic phrases like \"consult a financial advisor\"."
    )
