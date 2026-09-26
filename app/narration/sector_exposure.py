"""Narration for the sector_exposure insight (see docs/INSIGHTS.md §1).

Adapts the closed draft prompt from that section: fixed instructions,
plus the current portfolio's sector rows and missing sectors rendered as
text. No calculation happens here — every number is already computed by
`app/metrics/sector_exposure.py`; this module only formats it.
"""

from app.narration.registry import register_narrator
from app.services.llm import generate_narration
from app.types import LLMAnalysis, SectorExposure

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


def build_prompt(enriched: dict) -> str:
    sectors: list[SectorExposure] = enriched.get("sectors", [])
    missing_sectors: list[str] = enriched.get("missing_sectors", [])

    sector_lines = "\n".join(_format_sector_line(s) for s in sectors)
    missing_line = (
        ", ".join(missing_sectors)
        if missing_sectors
        else "ninguno — la cartera toca los 11 sectores conocidos"
    )

    return (
        "Sos un analista financiero. A continuación tenés la exposición sectorial "
        "agregada de un portfolio de ETFs, ya resuelta — sectores presentes con su "
        "nivel de concentración, y sectores en los que el portafolio no tiene nada.\n\n"
        "Sectores presentes (ya ordenados de mayor a menor, con qué ETF aporta más y "
        "si están marcados por sobre-concentración):\n"
        f"{sector_lines}\n\n"
        f"Sectores sin ninguna exposición: {missing_line}.\n\n"
        "Criterio de análisis:\n"
        "- Los niveles ALTO/MODERADO ya están calculados comparando cada sector "
        "contra un reparto parejo entre los sectores que sí tenés — no repitas ese "
        "cálculo ni lo cuestiones.\n"
        "- Prestá atención al overlap silencioso: si un sector marcado ALTO viene de "
        "más de un ETF, el efecto diversificador de \"tener varios ETFs\" es más "
        "aparente que real.\n"
        "- La lista de sectores sin exposición es un hecho aparte, no una alerta de "
        "la misma naturaleza que la concentración — mencionala siempre, incluso si "
        "no hay ningún sector concentrado.\n\n"
        "Tu respuesta (4-6 oraciones, en español, directa y accionable):\n"
        "1. Si hay sectores ALTO o MODERADO, identificalos y explicá el riesgo, "
        "priorizando los ALTO. Si no hay ninguno, indicá que la cartera está en "
        "un rango razonable en cuanto a concentración.\n"
        "2. Mencioná los sectores sin exposición como dato aparte — no es lo mismo "
        "\"tenés demasiado en Technology\" que \"no tenés nada en Real Estate\", son "
        "dos observaciones distintas.\n"
        "3. Sugerí una dirección de diversificación general, sin recomendar tickers "
        "o ETFs específicos.\n"
        "4. No uses frases genéricas tipo \"consulte a un asesor financiero\"."
    )


@register_narrator("sector_exposure")
def narrate(enriched: dict) -> LLMAnalysis:
    sectors = enriched.get("sectors")
    if not sectors:
        return {
            "summary": "No hay datos suficientes para generar un análisis.",
            "available": False,
        }
    return generate_narration(build_prompt(enriched))
