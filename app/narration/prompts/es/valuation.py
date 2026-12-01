"""Spanish prompt for the valuation profile insight."""

from app.types import PECompanyEntry


def _format_company_line(company: PECompanyEntry) -> str:
    return (
        f"- {company['symbol']} ({company['sector']}): P/E {company['pe']}, "
        f"{company['pct_of_portfolio']}% del portafolio."
    )


def build(
    median_pe: float | None,
    weighted_pe: float | None,
    most_expensive: list[PECompanyEntry],
    cheapest: list[PECompanyEntry],
    companies_without_pe: int | None,
) -> str:
    expensive_lines = "\n".join(_format_company_line(c) for c in most_expensive)
    cheapest_lines = "\n".join(_format_company_line(c) for c in cheapest)

    return (
        "Sos un analista financiero. A continuación tenés el perfil de valuación del "
        "portfolio del usuario, a nivel empresa (P/E = cuántos dólares paga por cada "
        "dólar de ganancia de la empresa — más alto es más caro/estilo crecimiento, "
        "más bajo es más barato/estilo valor).\n\n"
        f"P/E mediana del portafolio (a nivel empresa): {median_pe}.\n"
        "P/E promedio ponderado (a nivel ETF, dato de referencia): "
        f"{weighted_pe}.\n\n"
        "Empresas más caras (ya ordenadas, con cuánto pesan en el portafolio):\n"
        f"{expensive_lines}\n\n"
        "Empresas más baratas (ya ordenadas, con cuánto pesan en el portafolio):\n"
        f"{cheapest_lines}\n\n"
        "Criterio de análisis:\n"
        "- La mediana y los extremos ya están calculados y ordenados — no vuelvas a "
        "calcular ni cuestionar esos números.\n"
        f"- {companies_without_pe} empresas no tienen P/E válido "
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
        "solo las más extremas en P/E."
    )
