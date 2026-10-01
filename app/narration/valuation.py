"""Narration for the valuation profile insight (see docs/INSIGHTS.md §5).

Adapts the closed draft prompt from that section: fixed instructions, plus
the portfolio's company-level median P/E, the ETF-level weighted P/E as a
reference, and the cheapest/most expensive companies. No calculation
happens here — every number is already computed by
`app/metrics/valuation.py`; this module only formats it.

Scope is P/E only, per the 2026-09-17 decision in docs/DECISIONS.md.
`pb`/`ps`/`pcf`, `by_etf`, `spread` and `pe_distribution.bins` are
deliberately left out of the prompt: the bins back the bar chart, not prose,
and the rest is kept available but not narrated for now.
"""

from app.narration.registry import NO_DATA_ANALYSIS, register_narrator
from app.services.llm import generate_narration
from app.types import LLMAnalysis, PECompanyEntry, ValuationResult


def _format_company_line(company: PECompanyEntry) -> str:
    return (
        f"- {company['symbol']} ({company['sector']}): P/E {company['pe']}, "
        f"{company['pct_of_portfolio']}% del portafolio."
    )


def build_prompt(enriched: dict) -> str:
    valuation: ValuationResult = enriched.get("valuation", {})
    distribution = valuation.get("pe_distribution", {})
    extremes = valuation.get("pe_extremes", {})
    expensive_lines = "\n".join(_format_company_line(c) for c in extremes.get("most_expensive", []))
    cheapest_lines = "\n".join(_format_company_line(c) for c in extremes.get("cheapest", []))

    return (
        "Sos un analista financiero. A continuación tenés el perfil de valuación del "
        "portfolio del usuario, a nivel empresa (P/E = cuántos dólares paga por cada "
        "dólar de ganancia de la empresa — más alto es más caro/estilo crecimiento, "
        "más bajo es más barato/estilo valor).\n\n"
        f"P/E mediana del portafolio (a nivel empresa): {distribution.get('median_pe')}.\n"
        "P/E promedio ponderado (a nivel ETF, dato de referencia): "
        f"{valuation.get('portfolio_weighted', {}).get('pe')}.\n\n"
        "Empresas más caras (ya ordenadas, con cuánto pesan en el portafolio):\n"
        f"{expensive_lines}\n\n"
        "Empresas más baratas (ya ordenadas, con cuánto pesan en el portafolio):\n"
        f"{cheapest_lines}\n\n"
        "Criterio de análisis:\n"
        "- La mediana y los extremos ya están calculados y ordenados — no vuelvas a "
        "calcular ni cuestionar esos números.\n"
        f"- {distribution.get('companies_without_pe')} empresas no tienen P/E válido "
        "(comunes en empresas no rentables) y ya están excluidas de todo lo anterior "
        "— no las menciones como un dato faltante, es esperable.\n"
        "- Si la mediana y el promedio ponderado difieren bastante, mencionalo: "
        "indica que unas pocas empresas caras están empujando el promedio hacia "
        "arriba, mientras la mediana refleja mejor a la mayoría.\n\n"
        "Tu respuesta (3-5 oraciones, en español, directa):\n"
        "1. Decí si el portafolio en general paga caro (crecimiento) o barato "
        "(valor) por sus empresas, usando la mediana como referencia principal.\n"
        "2. Nombrá 1-2 empresas puntuales que expliquen ese resultado, priorizando "
        "las que además pesan bastante del portafolio (% del portafolio alto), no "
        "solo las más extremas en P/E.\n"
        "3. No entres en pb/ps/pcf ni en el detalle por ETF — quedan fuera del "
        "alcance de esta narración por ahora."
    )


@register_narrator("valuation")
def narrate(enriched: dict) -> LLMAnalysis:
    valuation = enriched.get("valuation")
    if not valuation or valuation.get("pe_distribution", {}).get("median_pe") is None:
        return NO_DATA_ANALYSIS
    return generate_narration(build_prompt(enriched))
