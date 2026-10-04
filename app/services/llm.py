import logging
import math
import os

import ollama

from app.types import LLMAnalysis

logger = logging.getLogger(__name__)

DEFAULT_OLLAMA_HOST = "http://localhost:11434"
DEFAULT_OLLAMA_MODEL = "llama3.1"
OLLAMA_TIMEOUT_SECONDS = 30.0

# Ollama's own default context depends on the machine's VRAM, so the app always
# sends one explicitly. A prompt that does not fit `DEFAULT_NUM_CTX` gets a
# larger context for that call only, up to `DEFAULT_MAX_NUM_CTX`.
DEFAULT_NUM_CTX = 4096
DEFAULT_MAX_NUM_CTX = 16384
# Measured with llama3.1 on a Spanish prompt: ~2.5 characters per token. 2.0 errs on
# the safe side: overestimating only costs a bigger context, underestimating truncates.
CHARS_PER_TOKEN = 2.0
RESPONSE_TOKEN_RESERVE = 1024
CONTEXT_STEP = 2048


def get_ollama_model() -> str:
    """Return the Ollama model name from `OLLAMA_MODEL`, or the default."""
    return os.environ.get("OLLAMA_MODEL", DEFAULT_OLLAMA_MODEL)


def _int_env(name: str, default: int) -> int:
    """Read a positive integer from the environment, falling back to `default` (with a warning) if invalid."""
    raw = os.environ.get(name)
    if raw is None:
        return default
    try:
        value = int(raw)
    except ValueError:
        value = 0
    if value <= 0:
        logger.warning("Ignoring invalid %s=%r, using %d", name, raw, default)
        return default
    return value


def _required_context(prompt: str) -> int:
    """Estimate the context size (in tokens) needed for `prompt` plus the answer, rounded up."""
    needed = math.ceil(len(prompt) / CHARS_PER_TOKEN) + RESPONSE_TOKEN_RESERVE
    return math.ceil(needed / CONTEXT_STEP) * CONTEXT_STEP


def generate_narration(prompt: str) -> LLMAnalysis:
    """Sends `prompt` to Ollama and returns the result, isolating any
    failure (connection, timeout, model error) behind `available: False`.

    Sizes the context window for the prompt: `OLLAMA_NUM_CTX` normally, a
    larger one (up to `OLLAMA_MAX_NUM_CTX`) when the estimated prompt does not
    fit, and `prompt_too_long` without calling the model when even that is not
    enough. A truncation the estimate missed is only logged.

    Insight-agnostic: callers (see `app/narration/`) own all prompt text
    and any "not enough data" short-circuiting. The result always carries
    the exact `prompt` sent; on failure `error` says which kind, and the
    underlying exception message goes to the log only.
    """
    host = os.environ.get("OLLAMA_HOST", DEFAULT_OLLAMA_HOST)
    model = get_ollama_model()

    base_ctx = _int_env("OLLAMA_NUM_CTX", DEFAULT_NUM_CTX)
    max_ctx = max(base_ctx, _int_env("OLLAMA_MAX_NUM_CTX", DEFAULT_MAX_NUM_CTX))
    required_ctx = _required_context(prompt)
    if required_ctx > max_ctx:
        logger.warning(
            "Prompt too long for the model context (needs ~%d tokens, max %d): not sent",
            required_ctx,
            max_ctx,
        )
        return {
            "summary": "LLM analysis unavailable (prompt too long).",
            "available": False,
            "error": "prompt_too_long",
            "prompt": prompt,
        }
    num_ctx = max(base_ctx, required_ctx)

    try:
        client = ollama.Client(host=host, timeout=OLLAMA_TIMEOUT_SECONDS)
        response = client.chat(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            options={"num_ctx": num_ctx},
        )
        summary = (response["message"]["content"] or "").strip()
    except Exception as e:
        logger.warning("Ollama call failed (model=%s, host=%s): %s", model, host, e)
        return {
            "summary": f"LLM analysis unavailable ({e.__class__.__name__}).",
            "available": False,
            "error": "llm_error",
            "prompt": prompt,
        }

    # Ollama silently drops the middle of a prompt that overflows the context,
    # and then reports the context size as the number of tokens it read.
    if (response.get("prompt_eval_count") or 0) >= num_ctx:
        logger.warning("Ollama truncated the prompt (model=%s, num_ctx=%d)", model, num_ctx)

    if not summary:
        logger.warning("Ollama returned an empty response (model=%s)", model)
        return {
            "summary": "LLM analysis unavailable (empty response).",
            "available": False,
            "error": "empty_response",
            "prompt": prompt,
        }

    return {"summary": summary, "available": True, "prompt": prompt}
