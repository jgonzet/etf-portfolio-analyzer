"""Spanish prompt for the concentration insight."""

from app.types import ConcentrationHolding, ConcentrationNarrationPlan

_LEVEL_LABEL = {"high": "ALTA", "moderate": "MODERADA"}

NO_FLAGGED_SUMMARY = (
    "No hay empresas con sobre-exposición ALTA ni MODERADA: ninguna tiene un peso "
    "desproporcionado en el portafolio ni dentro de su sector."
)
"""The answer when nothing is flagged, given without calling the model."""


def _format_example(holding: ConcentrationHolding) -> str:
    etfs = ", ".join(sorted(holding["exposure_by_etf"]))
    line = (
        f"- {holding['symbol']} ({holding['sector']}): {holding['pct_of_portfolio']}% del portafolio, "
        f"{holding['pct_of_sector']}% de su sector, en {holding['etf_count']} ETF(s) ({etfs})."
    )
    if holding["sector_overweight_level"] != "normal":
        line += f" La concentración de {holding['sector']} viene en buena parte de esta empresa."
    if holding["etf_count"] == 1:
        line += f" Se corrige reduciendo la posición en {etfs}."
    else:
        line += (
            f" Está en {holding['etf_count']} ETFs: es un patrón estructural, no se arregla "
            "con una sola venta."
        )
    return line


def build(plan: ConcentrationNarrationPlan) -> str:
    level = _LEVEL_LABEL[plan["level"]]
    example_lines = "\n".join(_format_example(h) for h in plan["examples"])

    return (
        "Sos un analista financiero. A continuación tenés el resultado del análisis de "
        "sobre-exposición a empresas puntuales del portfolio del usuario, ya resuelto: "
        "cuántas empresas están marcadas y cuáles nombrar como ejemplo.\n\n"
        f"Empresas con sobre-exposición {level} (en el portafolio o dentro de su sector): "
        f"{plan['flagged_count']}.\n\n"
        "Ejemplos a nombrar (ya elegidos y ordenados, cada uno con lo que hay que decir de él):\n"
        f"{example_lines}\n\n"
        "Criterio de análisis:\n"
        f"- El nivel {level} ya está calculado comparando la plata en cada empresa contra "
        "un reparto parejo: no lo cuestiones ni lo recalcules.\n"
        "- Citá los números tal cual vienen. No sumes porcentajes ni calcules otros nuevos.\n"
        "- No nombres otras empresas que las de la lista de ejemplos.\n\n"
        "Tu respuesta (3-5 oraciones, en español, directa y accionable):\n"
        f"1. Decí cuántas empresas tienen sobre-exposición {level} y nombrá los ejemplos, "
        "en ese orden, con sus porcentajes.\n"
        "2. Para cada ejemplo, decí lo que indica su línea (de qué sector viene la "
        "concentración, y si se corrige con una venta o es un patrón estructural).\n"
        "3. No sugieras tickers ni ETFs de reemplazo, ni frases genéricas tipo "
        "\"consulte a un asesor financiero\"."
    )
