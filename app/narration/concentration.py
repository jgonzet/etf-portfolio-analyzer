"""Narration for the concentration insight (see docs/INSIGHTS.md §3).

Adapts the closed draft prompt from that section: fixed instructions, plus
the portfolio's holdings with their already-computed overweight levels. No
calculation happens here — every number is already computed by
`app/metrics/concentration.py`; this module only formats it. `etf_count`
and `pct_of_sector` ride along on each row so the prompt can apply the
closed prioritization rules (favor low `etf_count` among "high" holdings,
call out when a sector's concentration is really just one company) without
the LLM computing or looking anything up itself.
"""

from app.narration.registry import NO_DATA_ANALYSIS, register_narrator
from app.services.llm import generate_narration
from app.types import ConcentrationHolding, LLMAnalysis

_LEVEL_LABEL = {"high": "ALTA", "moderate": "MODERADA", "normal": "normal"}


def _format_holding_line(holding: ConcentrationHolding) -> str:
    etfs = ", ".join(sorted(holding["exposure_by_etf"]))
    portfolio_level = _LEVEL_LABEL[holding["portfolio_overweight_level"]]
    sector_level = _LEVEL_LABEL[holding["sector_overweight_level"]]
    return (
        f"- {holding['symbol']} ({holding['sector']}): ${holding['total_exposure']:,.2f}, "
        f"{holding['pct_of_portfolio']}% del portafolio, {holding['pct_of_sector']}% del sector, "
        f"{holding['etf_count']} ETF(s) ({etfs}). Sobre-exposición vs. portafolio: {portfolio_level}. "
        f"Sobre-exposición vs. sector: {sector_level}."
    )


_NO_FLAGGED_SUMMARY = (
    "No hay empresas con sobre-exposición ALTA ni MODERADA: ninguna tiene un peso "
    "desproporcionado en el portafolio ni dentro de su sector."
)


def _is_flagged(holding: ConcentrationHolding) -> bool:
    return holding["portfolio_overweight_level"] != "normal" or holding["sector_overweight_level"] != "normal"


def build_prompt(enriched: dict) -> str:
    holdings: list[ConcentrationHolding] = enriched.get("concentration", {}).get("holdings", [])
    # "normal" rows never feed any part of the answer, and on a real portfolio
    # they are most of the ~150 holdings (see issue #32).
    flagged = [h for h in holdings if _is_flagged(h)]
    holding_lines = "\n".join(_format_holding_line(h) for h in flagged)

    return (
        "Sos un analista financiero. A continuación tenés las empresas (holdings) del "
        "portfolio del usuario marcadas con sobre-exposición ALTA o MODERADA (las "
        "demás no se listan), sumando lo que aporta cada uno de sus ETFs. El análisis de sobre-exposición ya está "
        "resuelto en Python — no hace falta que lo vuelvas a calcular.\n\n"
        "Empresas marcadas (empresa: sector, exposición en USD, % del portafolio, "
        "% del sector, en cuántos ETFs aparece, nivel de sobre-exposición vs. "
        "portafolio, nivel de sobre-exposición vs. su sector):\n"
        f"{holding_lines}\n\n"
        "Criterio de análisis:\n"
        "- ALTA y MODERADA ya están calculadas comparando la plata real invertida en "
        "cada empresa contra un reparto parejo esperado (100% dividido la cantidad "
        "de empresas del portafolio, o de su sector). No cuestiones ni recalcules "
        "ese criterio, tomalo como un dato dado.\n"
        "- Priorizá las empresas marcadas ALTA. Si hay varias, dale prioridad a las "
        "que aparecen en pocos ETFs — esas se resuelven con una sola venta.\n"
        "- Si una empresa tiene % de sector alto además de sobre-exposición de "
        "sector ALTA o MODERADA, señalá que la concentración de ese sector viene "
        "principalmente de ella.\n"
        "- No listes cada empresa una por una: resumí el panorama general y bajá a "
        "1-2 ejemplos concretos como mucho.\n"
        "- No uses frases genéricas tipo \"consulte a un asesor financiero\".\n\n"
        "Tu respuesta (3-5 oraciones, en español, directa y accionable):\n"
        "1. Si hay empresas marcadas ALTA, identificalas y explicá el riesgo que "
        "representan. Si no hay ninguna, indicá que no hay sobre-exposición "
        "relevante a nivel empresa.\n"
        "2. Si corresponde, señalá si esa sobre-exposición viene acompañada de una "
        "concentración de sector fuerte (ver arriba).\n"
        "3. Sugerí una dirección de acción concreta (ej: reducir posición en X), "
        "sin sugerir tickers/ETFs de reemplazo específicos."
    )


@register_narrator("concentration")
def narrate(enriched: dict) -> LLMAnalysis:
    concentration = enriched.get("concentration")
    if not concentration or not concentration.get("holdings"):
        return NO_DATA_ANALYSIS
    if not any(_is_flagged(h) for h in concentration["holdings"]):
        # The answer is already known; asked about an empty list, the model
        # invents flagged companies or rambles (checked by hand on #32).
        return {"summary": _NO_FLAGGED_SUMMARY, "available": True}
    return generate_narration(build_prompt(enriched))
