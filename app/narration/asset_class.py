"""Narration for the asset class split insight (see docs/INSIGHTS.md §4).

Adapts the closed draft prompt from that section: fixed instructions, plus
the portfolio's stock/bond/cash/preferred composition. No calculation
happens here — every number is already computed by
`app/metrics/asset_class.py`; this module only formats it.

Only the headline (always narrated) is implemented here. The
`bond_breakdown`/`cash_breakdown`/`preferred_breakdown` data is deliberately
left out — per the closed narration direction, it exists to answer a
follow-up question ("why do I have so much in bonds?"), and the app has no
mechanism yet to receive one (see issue #22). Narrating it proactively
would also go against the closed direction of stating the headline split
without judging it.
"""

from app.narration.registry import NO_DATA_ANALYSIS, register_narrator
from app.services.llm import generate_narration
from app.types import AssetClassPortfolio, LLMAnalysis


def build_prompt(enriched: dict) -> str:
    portfolio: AssetClassPortfolio = enriched.get("asset_class", {}).get("portfolio", {})

    return (
        "Sos un analista financiero. A continuación tenés la composición del "
        "portfolio del usuario en acciones, bonos, cash y acciones preferentes, "
        "ya calculada y ponderada por lo que realmente tiene invertido en cada "
        "ETF.\n\n"
        f"Composición del portafolio: {portfolio.get('stock_pct')}% acciones, "
        f"{portfolio.get('bond_pct')}% bonos, {portfolio.get('cash_pct')}% cash, "
        f"{portfolio.get('preferred_pct')}% preferentes.\n\n"
        "Criterio de análisis:\n"
        "- Los porcentajes ya están calculados, no los recalcules ni los "
        "cuestiones.\n"
        "- No hay un umbral de \"esto es mucho/poco\" para esta métrica en "
        "particular — no la trates como una alerta. Simplemente informá la "
        "composición real.\n\n"
        "Tu respuesta (2-4 oraciones, en español, directa):\n"
        "1. Decí la composición del portafolio tal cual está (acciones vs. el "
        "resto).\n"
        "2. Si el % de bonos, cash o preferentes es notoriamente bajo o nulo, "
        "mencionalo como dato relevante (poco colchón defensivo).\n"
        "3. No entres en el detalle por ETF — ese dato existe para responder un "
        "follow-up puntual, no para este resumen."
    )


@register_narrator("asset_class")
def narrate(enriched: dict) -> LLMAnalysis:
    asset_class = enriched.get("asset_class")
    if not asset_class or not asset_class.get("portfolio"):
        return NO_DATA_ANALYSIS
    return generate_narration(build_prompt(enriched))
