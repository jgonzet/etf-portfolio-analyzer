from typing import Literal

from app.services.llm import _build_prompt
from app.types import SectorExposure


def make_sector(
    sector: str,
    percent: float,
    concentration_level: Literal["normal", "moderate", "high"],
) -> SectorExposure:
    return {
        "sector": sector,
        "total_exposure": percent * 10.0,
        "percent": percent,
        "exposure_by_etf": {"VOO": percent * 10.0},
        "exposure_pct_by_etf": {"VOO": 100.0},
        "concentration_level": concentration_level,
    }


def test_build_prompt_marks_high_concentration_sector() -> None:
    sectors = [make_sector("Technology", 75.0, concentration_level="high")]

    prompt = _build_prompt(sectors)

    assert "- Technology: 75.0% ($750.00), ETFs: VOO [ALTO]" in prompt


def test_build_prompt_marks_moderate_concentration_sector() -> None:
    sectors = [make_sector("Energy", 40.0, concentration_level="moderate")]

    prompt = _build_prompt(sectors)

    assert "- Energy: 40.0% ($400.00), ETFs: VOO [MODERADO]" in prompt


def test_build_prompt_does_not_mark_normal_sector() -> None:
    sectors = [make_sector("Financial Services", 25.0, concentration_level="normal")]

    prompt = _build_prompt(sectors)

    assert "- Financial Services: 25.0% ($250.00), ETFs: VOO\n" in prompt


def test_build_prompt_marks_only_the_flagged_sectors() -> None:
    sectors = [
        make_sector("Technology", 75.0, concentration_level="high"),
        make_sector("Energy", 40.0, concentration_level="moderate"),
        make_sector("Financial Services", 25.0, concentration_level="normal"),
    ]

    prompt = _build_prompt(sectors)

    tech_line = next(line for line in prompt.splitlines() if line.startswith("- Technology"))
    energy_line = next(line for line in prompt.splitlines() if line.startswith("- Energy"))
    financial_line = next(line for line in prompt.splitlines() if line.startswith("- Financial Services"))
    assert tech_line.endswith("[ALTO]")
    assert energy_line.endswith("[MODERADO]")
    assert not financial_line.endswith("[ALTO]")
    assert not financial_line.endswith("[MODERADO]")
