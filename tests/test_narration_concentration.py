import pytest

import app.narration.concentration as concentration
from app.narration.concentration import build_prompt, narrate
from app.narration.registry import NO_DATA_ANALYSIS
from app.services.llm import DEFAULT_NUM_CTX, _required_context
from app.types import ConcentrationHolding, LLMAnalysis, OverweightLevel


def make_holding(symbol: str, portfolio: OverweightLevel, sector: OverweightLevel) -> ConcentrationHolding:
    return {
        "symbol": symbol,
        "sector": "Technology",
        "total_exposure": 100.0,
        "pct_of_portfolio": 1.0,
        "pct_of_sector": 10.0,
        "etf_count": 1,
        "exposure_by_etf": {"ETF1": 100.0},
        "portfolio_overweight_level": portfolio,
        "sector_overweight_level": sector,
    }


def enriched_with(holdings: list[ConcentrationHolding]) -> dict:
    return {"concentration": {"holdings": holdings}}


def capture_calls(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    prompts: list[str] = []

    def fake_generate(prompt: str) -> LLMAnalysis:
        prompts.append(prompt)
        return {"summary": "narrated", "available": True, "prompt": prompt}

    monkeypatch.setattr(concentration, "generate_narration", fake_generate)
    return prompts


def test_prompt_names_high_examples_portfolio_high_first_and_skips_moderate() -> None:
    prompt = build_prompt(
        enriched_with(
            [
                make_holding("SECTORONLY", "normal", "high"),
                make_holding("PORTONLY", "moderate", "normal"),
                make_holding("BOTHHIGH", "high", "high"),
                make_holding("PLAIN", "normal", "normal"),
            ]
        ),
        "es",
    )

    assert "- BOTHHIGH" in prompt
    assert "- SECTORONLY" in prompt
    assert "PORTONLY" not in prompt  # MODERATE is only narrated when nothing is HIGH
    assert "PLAIN" not in prompt
    assert prompt.index("BOTHHIGH") < prompt.index("SECTORONLY")  # HIGH against the portfolio first


def test_prompt_names_moderate_examples_when_nothing_is_high() -> None:
    prompt = build_prompt(enriched_with([make_holding("MOD", "moderate", "normal")]), "es")

    assert "- MOD" in prompt
    assert "MODERADA" in prompt


def test_build_prompt_does_not_modify_the_input() -> None:
    holdings = [make_holding("A", "high", "high"), make_holding("B", "normal", "normal")]
    enriched = enriched_with(holdings)

    build_prompt(enriched, "es")

    assert [h["symbol"] for h in enriched["concentration"]["holdings"]] == ["A", "B"]


def test_narrate_sends_the_filtered_prompt_to_the_model(monkeypatch: pytest.MonkeyPatch) -> None:
    prompts = capture_calls(monkeypatch)

    result = narrate(enriched_with([make_holding("A", "high", "high"), make_holding("B", "normal", "normal")]), "es")

    assert result["available"] is True
    assert len(prompts) == 1
    assert "- A " in prompts[0]
    assert "- B " not in prompts[0]


def test_narrate_answers_without_the_model_when_nothing_is_flagged(monkeypatch: pytest.MonkeyPatch) -> None:
    prompts = capture_calls(monkeypatch)

    result = narrate(enriched_with([make_holding("A", "normal", "normal"), make_holding("B", "normal", "normal")]), "es")

    assert result["available"] is True
    assert "No hay empresas con sobre-exposición ALTA ni MODERADA" in result["summary"]
    assert "prompt" not in result
    assert prompts == []


@pytest.mark.parametrize("enriched", [{}, {"concentration": {}}, enriched_with([])])
def test_narrate_without_holdings_is_no_data(enriched: dict) -> None:
    assert narrate(enriched, "es") == NO_DATA_ANALYSIS


def test_a_large_portfolio_with_few_flagged_holdings_fits_the_default_context() -> None:
    """The regression behind #32: ~150 holdings used to build a ~10k-token prompt."""
    holdings = [make_holding(f"N{i}", "normal", "normal") for i in range(128)]
    holdings += [make_holding(f"F{i}", "moderate", "high") for i in range(22)]

    prompt = build_prompt(enriched_with(holdings), "es")

    assert _required_context(prompt) <= DEFAULT_NUM_CTX
