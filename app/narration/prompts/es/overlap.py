"""Spanish prompt for the overlap insight."""

from app.types import OverlapByETF


def _format_etf_line(etf: OverlapByETF) -> str:
    return f"- {etf['etf']}: {etf['retained_if_removed_pct']}% retenido si se vendiera."


def build(overall_pct: float, above_average: list[OverlapByETF]) -> str:
    if above_average:
        above_block = (
            "ETFs con superposición por encima del promedio del portafolio (ya "
            "identificados, ordenados de mayor a menor):\n"
            + "\n".join(_format_etf_line(etf) for etf in above_average)
            + "\n\n"
        )
        etf_step = (
            "2. Nombrá los ETFs de la lista de arriba, en ese orden, como los que más "
            "superposición tienen — sin asumir que hay que vender ninguno, solo "
            "señalando el dato.\n"
        )
    else:
        above_block = ""
        etf_step = "2. Decí que ningún ETF se destaca por encima del promedio del portafolio.\n"

    return (
        "Sos un analista financiero. A continuación tenés cuánta superposición hay "
        "entre los ETFs del portfolio del usuario — empresas que aparecen en más de "
        "uno de sus ETFs a la vez.\n\n"
        f"Superposición general del portafolio: {overall_pct}% de la plata total está "
        "en empresas que tenés repetidas en 2 o más ETFs.\n\n"
        f"{above_block}"
        "Criterio de análisis:\n"
        "- Los porcentajes y qué ETFs están por encima del promedio ya están "
        "calculados: citalos tal cual. No los recalcules, no los sumes ni decidas "
        "un umbral.\n"
        "- \"Retenido si se vendiera\" significa \"si vendieras este ETF, qué % de esa "
        "plata seguirías teniendo cubierta por tus otros ETFs\".\n"
        "- No califiques la superposición como alta, baja, buena o mala: puede ser "
        "una decisión consciente del usuario (ej: querer más exposición a ciertas "
        "empresas).\n"
        "- No hagas comparaciones ETF contra ETF de a pares — el dato ya está resuelto "
        "a nivel portafolio.\n\n"
        "Tu respuesta (2-3 oraciones, en español, directa):\n"
        "1. Decí el porcentaje de superposición general del portafolio, tal cual.\n"
        f"{etf_step}"
        "3. No sugieras qué ETF específico vender ni qué comprar en su lugar."
    )
