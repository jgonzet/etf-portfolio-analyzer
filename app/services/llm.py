import logging
import os

import ollama

from app.types import LLMAnalysis

logger = logging.getLogger(__name__)

DEFAULT_OLLAMA_HOST = "http://localhost:11434"
DEFAULT_OLLAMA_MODEL = "llama3.1"
OLLAMA_TIMEOUT_SECONDS = 30.0


def get_ollama_model() -> str:
    """Return the Ollama model name from `OLLAMA_MODEL`, or the default."""
    return os.environ.get("OLLAMA_MODEL", DEFAULT_OLLAMA_MODEL)


def generate_narration(prompt: str) -> LLMAnalysis:
    """Sends `prompt` to Ollama and returns the result, isolating any
    failure (connection, timeout, model error) behind `available: False`.

    Insight-agnostic: callers (see `app/narration/`) own all prompt text
    and any "not enough data" short-circuiting. The result always carries
    the exact `prompt` sent; on failure `error` says which kind, and the
    underlying exception message goes to the log only.
    """
    host = os.environ.get("OLLAMA_HOST", DEFAULT_OLLAMA_HOST)
    model = get_ollama_model()

    try:
        client = ollama.Client(host=host, timeout=OLLAMA_TIMEOUT_SECONDS)
        response = client.chat(
            model=model,
            messages=[{"role": "user", "content": prompt}],
        )
        summary = (response["message"]["content"] or "").strip()
    except Exception as e:
        logger.warning("Ollama call failed (model=%s, host=%s): %s", model, host, e)
        return {
            "summary": f"Análisis con LLM no disponible ({e.__class__.__name__}).",
            "available": False,
            "error": "llm_error",
            "prompt": prompt,
        }

    if not summary:
        logger.warning("Ollama returned an empty response (model=%s)", model)
        return {
            "summary": "Análisis con LLM no disponible (respuesta vacía).",
            "available": False,
            "error": "empty_response",
            "prompt": prompt,
        }

    return {"summary": summary, "available": True, "prompt": prompt}
