"""Registry and orchestration for insight narration via the LLM.

Each insight module registers a `narrate(enriched, language)` function with
`@register_narrator(name)`. `run_narrations` invokes every registered
narrator, one insight's Ollama call at a time — sequential for now (see
docs/DECISIONS.md); isolating failures the same way `generate_narration`
already isolates a single call's failure.
"""

import logging
from typing import Callable

from app.types import Language, LLMAnalysis

logger = logging.getLogger(__name__)

NarratorFn = Callable[[dict, Language], LLMAnalysis]

_REGISTRY: dict[str, NarratorFn] = {}

NO_DATA_ANALYSIS: LLMAnalysis = {
    "summary": "Not enough data to generate an analysis.",
    "available": False,
    "error": "no_data",
}
"""Shared early-return value for `narrate()` when `enriched` is missing the
data this insight needs — one definition so every narration module's
"nothing to narrate" guard returns the exact same text, not a
independently-typed copy per file."""


def register_narrator(name: str) -> Callable[[NarratorFn], NarratorFn]:
    """Decorator that registers an insight's `narrate` function under `name`."""

    def decorator(fn: NarratorFn) -> NarratorFn:
        if name in _REGISTRY:
            raise ValueError(f"A narrator named {name!r} is already registered")
        _REGISTRY[name] = fn
        return fn

    return decorator


def run_narrations(enriched: dict, language: Language) -> dict[str, LLMAnalysis]:
    """Run every registered narrator against `enriched` in `language`, keyed by name.

    A narrator that raises doesn't take down the rest: its entry gets a
    synthetic `available: False` result instead, same spirit as a single
    `generate_narration` call failing. Any result with an `error` is logged
    with the narrator's name — the one place that knows which insight it was.
    """
    results: dict[str, LLMAnalysis] = {}

    for name, narrate in _REGISTRY.items():
        try:
            result = narrate(enriched, language)
        except Exception as e:
            logger.warning("Narrator %r failed: %s", name, e)
            results[name] = {
                "summary": f"LLM analysis unavailable ({e.__class__.__name__}).",
                "available": False,
                "error": "narrator_error",
            }
            continue

        if "error" in result:
            logger.warning("Narrator %r finished with error=%s", name, result["error"])
        results[name] = result

    return results
