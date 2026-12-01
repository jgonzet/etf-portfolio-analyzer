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
        "- Los porcentajes ya están calculados: citalos tal cual. No los "
        "recalcules, no los sumes entre sí ni los cuestiones.\n"
        "- No hay un umbral de \"esto es mucho/poco\" para esta métrica: no "
        "califiques ningún porcentaje como alto, bajo, suficiente o insuficiente. "
        "Simplemente informá la composición real.\n\n"
        "Tu respuesta (1-2 oraciones, en español, directa):\n"
        "1. Decí la composición del portafolio con los cuatro porcentajes tal "
        "cual están: acciones, bonos, cash y preferentes.\n"
        "2. No entres en el detalle por ETF — ese dato existe para responder un "
        "follow-up puntual, no para este resumen."
    )
