"""Spanish prompt for the asset class split insight."""

from app.types import AssetClassPortfolio


def build(portfolio: AssetClassPortfolio) -> str:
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
