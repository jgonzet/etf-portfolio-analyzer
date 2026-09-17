import pytest

from app.metrics.context import MetricContext
from app.metrics.sector_exposure import compute
from app.types import ExposureBySymbol


def make_exposure(
    symbol: str,
    sector: str,
    total_exposure: float,
    exposure_by_etf: dict[str, float],
    pe: float | None = None,
) -> ExposureBySymbol:
    return {
        "symbol": symbol,
        "name": symbol,
        "sector": sector,
        "pe": pe,
        "total_exposure": total_exposure,
        "exposure_by_etf": exposure_by_etf,
    }


def make_context(weighted: list[ExposureBySymbol]) -> MetricContext:
    return {
        "portfolio": [],
        "holdings": [],
        "weighted": weighted,
        "etf_usd_exposure": {},
        "total_usd_exposure": 0.0,
        "excluded": [],
        "asset_classes": {},
        "equity_holdings": {},
        "fund_operations": {},
    }


@pytest.fixture
def weighted_two_sectors() -> list[ExposureBySymbol]:
    return [
        make_exposure("NVDA", "Technology", 600.0, {"VOO": 400.0, "QQQ": 200.0}),
        make_exposure("MSFT", "Technology", 150.0, {"VOO": 150.0}),
        make_exposure("JPM", "Financial Services", 250.0, {"SPY": 250.0}),
    ]


def test_compute_aggregates_symbols_in_same_sector(
    weighted_two_sectors: list[ExposureBySymbol],
) -> None:
    ctx = make_context(weighted_two_sectors)
    result = {s["sector"]: s for s in compute(ctx)["sectors"]}

    tech = result["Technology"]
    assert tech["total_exposure"] == pytest.approx(750.0)
    assert tech["exposure_by_etf"] == pytest.approx({"VOO": 550.0, "QQQ": 200.0})


def test_compute_percent_adds_up_to_100(
    weighted_two_sectors: list[ExposureBySymbol],
) -> None:
    ctx = make_context(weighted_two_sectors)
    result = compute(ctx)["sectors"]

    assert sum(s["percent"] for s in result) == pytest.approx(100.0)


# --- is_concentrated -----------------------------------------------------


def test_compute_flags_sector_above_threshold_as_concentrated(
    weighted_two_sectors: list[ExposureBySymbol],
) -> None:
    ctx = make_context(weighted_two_sectors)
    result = {s["sector"]: s for s in compute(ctx)["sectors"]}

    assert result["Technology"]["percent"] == pytest.approx(75.0)
    assert result["Technology"]["is_concentrated"] is True
    assert result["Financial Services"]["percent"] == pytest.approx(25.0)
    assert result["Financial Services"]["is_concentrated"] is False


def test_compute_sector_exactly_at_threshold_is_not_concentrated() -> None:
    weighted = [
        make_exposure("NVDA", "Technology", 35.0, {"VOO": 35.0}),
        make_exposure("JPM", "Financial Services", 65.0, {"SPY": 65.0}),
    ]
    ctx = make_context(weighted)
    result = {s["sector"]: s for s in compute(ctx)["sectors"]}

    assert result["Technology"]["percent"] == pytest.approx(35.0)
    assert result["Technology"]["is_concentrated"] is False


def test_compute_is_concentrated_false_when_total_exposure_is_zero() -> None:
    weighted = [make_exposure("NVDA", "Technology", 0.0, {})]
    ctx = make_context(weighted)
    result = compute(ctx)["sectors"]

    assert result[0]["is_concentrated"] is False
