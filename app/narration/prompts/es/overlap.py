"""Spanish prompt for the overlap insight."""

from app.types import OverlapByETF


def _format_etf_line(etf: OverlapByETF) -> str:
    return f"- {etf['etf']}: {etf['retained_if_removed_pct']}% retenido si se vendiera."


def build(overall_pct: float, above_average: list[OverlapByETF]) -> str:
    above_lines = (
        "\n".join(_format_etf_line(etf) for etf in above_average)
        if above_average
        else "ninguno — ningún ETF individual está por encima del promedio del portafolio"
    )

    return (
        "Sos un analista financiero. A continuación tenés cuánta superposición hay "
        "entre los ETFs del portfolio del usuario — empresas que aparecen en más de "
        "uno de sus ETFs a la vez.\n\n"
        f"Superposición general del portafolio: {overall_pct}% de la plata total está "
        "en empresas que tenés repetidas en 2 o más ETFs.\n\n"
        "ETFs con superposición por encima del promedio del portafolio (ya "
        "identificados, ordenados de mayor a menor):\n"
        f"{above_lines}\n\n"
        "Criterio de análisis:\n"
        "- overall_overlap_pct y qué ETFs están por encima del promedio ya están "
        "calculados — no vuelvas a compararlos ni a decidir el umbral.\n"
        "- retained_if_removed_pct significa \"si vendieras este ETF, qué % de esa "
        "plata seguirías teniendo cubierta por tus otros ETFs\" — no asumas que "
        "\"alta superposición\" es necesariamente malo, puede ser una decisión "
        "consciente del usuario (ej: querer más exposición a ciertas empresas).\n"
        "- No hagas comparaciones ETF contra ETF de a pares — el dato ya está resuelto "
        "a nivel portafolio.\n\n"
        "Tu respuesta (2-4 oraciones, en español, directa):\n"
        "1. Decí el nivel general de superposición del portafolio.\n"
        "2. Si hay ETFs marcados por encima del promedio, nombralos — sin asumir que "
        "hay que vender ninguno, solo señalando el dato.\n"
        "3. No sugieras qué ETF específico vender ni qué comprar en su lugar."
    )
