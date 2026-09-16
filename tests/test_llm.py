from app.services.llm import _build_prompt
from app.types import SectorExposure


def make_sector(
    sector: str,
    percent: float,
    is_concentrated: bool,
) -> SectorExposure:
    return {
        "sector": sector,
        "total_exposure": percent * 10.0,
        "percent": percent,
        "exposure_by_etf": {"VOO": percent * 10.0},
        "is_concentrated": is_concentrated,
    }


def test_build_prompt_marks_concentrated_sector() -> None:
    sectors = [make_sector("Technology", 75.0, is_concentrated=True)]

    prompt = _build_prompt(sectors)

    assert "- Technology: 75.0% ($750.00), ETFs: VOO [CONCENTRADO]" in prompt


def test_build_prompt_does_not_mark_sector_below_threshold() -> None:
    sectors = [make_sector("Financial Services", 25.0, is_concentrated=False)]

    prompt = _build_prompt(sectors)

    assert "- Financial Services: 25.0% ($250.00), ETFs: VOO\n" in prompt


def test_build_prompt_marks_only_the_concentrated_sector() -> None:
    sectors = [
        make_sector("Technology", 75.0, is_concentrated=True),
        make_sector("Financial Services", 25.0, is_concentrated=False),
    ]

    prompt = _build_prompt(sectors)

    tech_line = next(line for line in prompt.splitlines() if line.startswith("- Technology"))
    financial_line = next(line for line in prompt.splitlines() if line.startswith("- Financial Services"))
    assert tech_line.endswith("[CONCENTRADO]")
    assert not financial_line.endswith("[CONCENTRADO]")
