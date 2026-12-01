"""Spanish prompt for the valuation profile insight."""

from app.types import MarketComparison, NamedPECompany

_POSITION_TEXT = {
    "below": "por debajo del mercado: el portafolio paga menos que el mercado por sus empresas (sesgo valor)",
    "in_line": "en línea con el mercado: el portafolio paga más o menos lo mismo que el mercado por sus empresas",
    "above": "por encima del mercado: el portafolio paga más que el mercado por sus empresas (sesgo crecimiento)",
}
_SIDE_TEXT = {"cheapest": "entre las más baratas del portafolio", "most_expensive": "entre las más caras del portafolio"}
_COMPANY_MARKET_TEXT = {
    "below": "barata también frente al mercado global",
    "in_line": "en línea con el mercado global",
    "above": "cara también frente al mercado global",
}


def _format_company_line(named: NamedPECompany) -> str:
    company = named["company"]
    return (
        f"- {company['symbol']} ({company['sector']}): P/E {company['pe']}, "
        f"{company['pct_of_portfolio']}% del portafolio, {_SIDE_TEXT[named['side']]}, {_COMPANY_MARKET_TEXT[named['market_position']]}."
    )


def build(
    median_pe: float | None,
    comparison: MarketComparison | None,
    named_companies: list[NamedPECompany],
    companies_without_pe: int | None,
) -> str:
    company_lines = "\n".join(_format_company_line(n) for n in named_companies)
    comparison_line = (
        f"Comparada con el P/E de referencia del mercado, {comparison['reference_pe']} "
        f"({comparison['reference_source']}), la mediana está {_POSITION_TEXT[comparison['position']]}.\n\n"
        if comparison
        else ""
    )

    return (
        "Sos un analista financiero. A continuación tenés el perfil de valuación del "
        "portfolio del usuario, a nivel empresa (P/E = cuántos dólares paga por cada "
        "dólar de ganancia de la empresa — más alto es más caro, más bajo es más "
        "barato).\n\n"
        f"P/E mediana del portafolio (a nivel empresa): {median_pe}.\n"
        f"{comparison_line}"
        "Empresas a nombrar (ya elegidas, primero las baratas, cada una con sus dos etiquetas):\n"
        f"{company_lines}\n\n"
        "Criterio de análisis:\n"
        "- Todos los números y todas las etiquetas (barata, cara, por debajo o por "
        "encima del mercado) ya están calculados: decilos tal cual. No vuelvas a "
        "calcular, sumar ni comparar números por tu cuenta.\n"
        "- No describas como cara una empresa cuya etiqueta dice que está entre las "
        "más baratas, ni al revés.\n"
        f"- {companies_without_pe} empresas no tienen P/E válido "
        "(comunes en empresas no rentables) y ya están excluidas de todo lo anterior "
        "— no las menciones como un dato faltante, es esperable.\n\n"
        "Tu respuesta (4-5 oraciones, en español, directa):\n"
        "1. Decí dónde está el portafolio respecto del mercado, usando la mediana y "
        "la comparación de arriba.\n"
        "2. Nombrá las empresas baratas de la lista de arriba y después las caras, "
        "cada una con sus dos etiquetas (dentro del portafolio y frente al mercado global)."
    )
