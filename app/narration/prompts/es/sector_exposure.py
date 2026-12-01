"""Spanish prompt for the sector_exposure insight."""

from app.types import SectorExposure, SectorNarrationPlan

_LEVEL_LABEL = {"high": "ALTO", "moderate": "MODERADO", "normal": "normal"}


def _format_etf_breakdown(pct_by_etf: dict[str, float]) -> str:
    """Renders which ETF(s) drive a sector's weight, most significant
    first — the data the "silent overlap" narration point needs (a sector
    fed by several ETFs at once looks diversified but isn't)."""
    ranked = sorted(pct_by_etf.items(), key=lambda kv: kv[1], reverse=True)
    if len(ranked) == 1:
        etf, _ = ranked[0]
        return f"100% vía {etf}"

    top = ranked[:3]
    parts = ", ".join(f"{etf} ({pct:.2f}%)" for etf, pct in top)
    remaining = len(ranked) - len(top)
    if remaining > 0:
        parts += f", + {remaining} ETF(s) más"
    return f"vía {parts}"


def _format_sector_line(sector: SectorExposure) -> str:
    breakdown = _format_etf_breakdown(sector["exposure_pct_by_etf"])
    level = _LEVEL_LABEL[sector["concentration_level"]]
    return (
        f"- {sector['sector']}: {sector['percent']}% "
        f"(${sector['total_exposure']:,.2f}), {breakdown}. Nivel: {level}."
    )


def _join(names: list[str]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} y {names[-1]}"


def _points(plan: SectorNarrationPlan) -> list[str]:
    """The points to make, in order: only the ones whose case applies."""
    points: list[str] = []
    # One point per sector: listing them together invites the model to add them up.
    for sector in plan["high"]:
        points.append(f"{sector} está en nivel ALTO: decilo y explicá el riesgo de concentración.")
    for sector in plan["moderate"]:
        points.append(f"{sector} está en nivel MODERADO: decilo.")
    if not plan["high"] and not plan["moderate"]:
        points.append("Ningún sector está sobre-concentrado: decí que la cartera está en un rango razonable en cuanto a concentración.")
    for item in plan["silent_overlap"]:
        points.append(
            f"{item['sector']} llega a través de {item['etf_count']} ETFs distintos: decí que tener varios "
            "ETFs no lo diversifica, porque todos suman al mismo sector."
        )
    if plan["missing"]:
        points.append(
            f"La cartera no tiene nada en {_join(plan['missing'])}: mencionalo como un dato aparte, "
            "no como una alerta de concentración."
        )
    if plan["diversify_toward"]:
        points.append(
            f"Sugerí diversificar hacia {_join(plan['diversify_toward'])}, como dirección general, "
            "sin recomendar tickers o ETFs específicos."
        )
    return points


def build(sectors: list[SectorExposure], plan: SectorNarrationPlan) -> str:
    sector_lines = "\n".join(_format_sector_line(s) for s in sectors)
    point_lines = "\n".join(f"{i}. {p}" for i, p in enumerate(_points(plan), start=1))

    return (
        "Sos un analista financiero. A continuación tenés la exposición sectorial "
        "agregada de un portfolio de ETFs, ya resuelta — sectores presentes con su "
        "nivel de concentración, y los puntos que tu respuesta tiene que cubrir.\n\n"
        "Sectores presentes (ya ordenados de mayor a menor, con qué ETF aporta más y "
        "su nivel de concentración):\n"
        f"{sector_lines}\n\n"
        "Criterio de análisis:\n"
        "- Los porcentajes son sobre la parte visible de la cartera (las 10 mayores "
        "empresas de cada ETF, que es lo que informa el proveedor de datos), no sobre "
        "el total. Al citarlos, no digas \"del portafolio\": decí \"de lo analizado\".\n"
        "- Citá cada porcentaje tal cual viene. No sumes porcentajes ni calcules "
        "otros nuevos.\n"
        "- Los niveles y los puntos de abajo ya están decididos: no los cuestiones "
        "ni agregues puntos que no estén en la lista.\n\n"
        "Puntos a cubrir, en este orden (una o dos oraciones cada uno, en español, "
        "directo y accionable):\n"
        f"{point_lines}\n\n"
        "No uses frases genéricas tipo \"consulte a un asesor financiero\"."
    )
