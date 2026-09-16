import os

import ollama

from app.metrics.sector_exposure import CONCENTRATION_THRESHOLD_PERCENT
from app.types import LLMAnalysis, SectorExposure

DEFAULT_OLLAMA_HOST = "http://localhost:11434"
DEFAULT_OLLAMA_MODEL = "llama3.1"
OLLAMA_TIMEOUT_SECONDS = 30.0


def _build_prompt(sectors: list[SectorExposure]) -> str:
    lines = [
        f"- {s['sector']}: {s['percent']}% (${s['total_exposure']:,.2f}), "
        f"ETFs: {', '.join(s['exposure_by_etf'])}"
        + (" [CONCENTRADO]" if s["is_concentrated"] else "")
        for s in sectors
    ]
    return (
        "Sos un analista financiero. A continuación tenés la exposición sectorial "
        "agregada de un portfolio de ETFs. Esta exposición ya contempla el overlap "
        "entre ETFs: si el mismo stock aparece en más de un ETF del portfolio, su "
        "exposición ya está sumada en un solo sector.\n\n"
        "Datos del portfolio:\n" + "\n".join(lines) + "\n\n"
        "Criterio de análisis:\n"
        f"- Los sectores marcados como [CONCENTRADO] ya superan, en cálculo exacto, "
        f"el umbral de riesgo de concentración (~{CONCENTRATION_THRESHOLD_PERCENT:.0f}% "
        "de la exposición total). No vuelvas a calcular ni cuestionar ese umbral: "
        "tomalo como un dato dado.\n"
        "- Prestá atención especial al overlap silencioso: si varios ETFs del "
        "portfolio comparten el mismo sector dominante, el efecto diversificador "
        "de tener 'varios ETFs' es más aparente que real.\n\n"
        "Tu respuesta (4-6 oraciones, en español, directa y accionable):\n"
        "1. Si hay sectores marcados como [CONCENTRADO], identificalos y explicá el riesgo "
        "de concentración que representan. Si no hay ninguno, indicá que la cartera está "
        "en un rango razonable.\n"
        "2. Sugerí en qué dirección diversificar (ej: reducir exposición a Technology, "
        "aumentar en sectores defensivos como Utilities o Consumer Staples), sin "
        "recomendar tickers o ETFs específicos.\n"
        "3. No uses frases genéricas tipo 'consulte a un asesor financiero'."
    )


def analyze_with_llm(sectors: list[SectorExposure]) -> LLMAnalysis:
    if not sectors:
        return {
            "summary": "No hay datos suficientes para generar un análisis.",
            "available": False,
        }

    host = os.environ.get("OLLAMA_HOST", DEFAULT_OLLAMA_HOST)
    model = os.environ.get("OLLAMA_MODEL", DEFAULT_OLLAMA_MODEL)

    try:
        client = ollama.Client(host=host, timeout=OLLAMA_TIMEOUT_SECONDS)
        response = client.chat(
            model=model,
            messages=[{"role": "user", "content": _build_prompt(sectors)}],
        )
        summary = (response["message"]["content"] or "").strip()
        return {"summary": summary, "available": True}
    except Exception as e:
        return {
            "summary": f"Análisis con LLM no disponible ({e.__class__.__name__}).",
            "available": False,
        }
