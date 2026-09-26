import os

import ollama

from app.types import LLMAnalysis

DEFAULT_OLLAMA_HOST = "http://localhost:11434"
DEFAULT_OLLAMA_MODEL = "llama3.1"
OLLAMA_TIMEOUT_SECONDS = 30.0


def generate_narration(prompt: str) -> LLMAnalysis:
    """Sends `prompt` to Ollama and returns the result, isolating any
    failure (connection, timeout, model error) behind `available: False`.

    Insight-agnostic: callers (see `app/narration/`) own all prompt text
    and any "not enough data" short-circuiting.
    """
    host = os.environ.get("OLLAMA_HOST", DEFAULT_OLLAMA_HOST)
    model = os.environ.get("OLLAMA_MODEL", DEFAULT_OLLAMA_MODEL)

    try:
        client = ollama.Client(host=host, timeout=OLLAMA_TIMEOUT_SECONDS)
        response = client.chat(
            model=model,
            messages=[{"role": "user", "content": prompt}],
        )
        summary = (response["message"]["content"] or "").strip()
        return {"summary": summary, "available": True}
    except Exception as e:
        return {
            "summary": f"Análisis con LLM no disponible ({e.__class__.__name__}).",
            "available": False,
        }
