import importlib

import pytest

from app.metrics import run_all
from app.metrics.context import MetricContext
from app.narration.registry import _REGISTRY
from app.types import Language

# Every registered narration builds its prompt in both languages from real
# metric output (computed here from a small synthetic portfolio), and each
# prompt asks for the answer in its own language.

ANSWER_LANGUAGE_MARKER: dict[Language, str] = {"es": "en español", "en": "in English"}


def _context() -> MetricContext:
    return {
        "holdings": [],
        "weighted": [
            {"symbol": "AAPL", "name": "Apple", "sector": "Technology", "pe": 30.0,
             "total_exposure": 600.0, "exposure_by_etf": {"VOO": 400.0, "QQQ": 200.0}},
            {"symbol": "JPM", "name": "JPMorgan", "sector": "Financial Services", "pe": 12.0,
             "total_exposure": 100.0, "exposure_by_etf": {"VOO": 100.0}},
            {"symbol": "XOM", "name": "Exxon", "sector": "Energy", "pe": None,
             "total_exposure": 50.0, "exposure_by_etf": {"VOO": 50.0}},
        ],
        "etf_usd_exposure": {"VOO": 1000.0, "QQQ": 500.0},
        "total_usd_exposure": 1500.0,
        "issues": [],
        "asset_classes": {
            "VOO": {"stock_pct": 99.0, "bond_pct": 0.0, "cash_pct": 1.0, "preferred_pct": 0.0},
            "QQQ": {"stock_pct": 100.0, "bond_pct": 0.0, "cash_pct": 0.0, "preferred_pct": 0.0},
        },
        "equity_holdings": {"VOO": {"pe": 24.0}, "QQQ": {"pe": 30.0}},
    }


@pytest.fixture(scope="module")
def enriched() -> dict:
    enriched, status = run_all(_context())
    assert all(s["available"] for s in status.values()), status
    return enriched


@pytest.mark.parametrize("insight", sorted(_REGISTRY))
@pytest.mark.parametrize("language", ["es", "en"])
def test_every_narration_builds_its_prompt_in_the_requested_language(
    enriched: dict, insight: str, language: Language
) -> None:
    module = importlib.import_module(f"app.narration.{insight}")

    prompt = module.build_prompt(enriched, language)

    other: Language = "en" if language == "es" else "es"
    assert ANSWER_LANGUAGE_MARKER[language] in prompt
    assert ANSWER_LANGUAGE_MARKER[other] not in prompt


def test_every_registered_narration_is_covered() -> None:
    assert sorted(_REGISTRY) == ["asset_class", "concentration", "overlap", "sector_exposure", "valuation"]
