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
        "holdings": [],
        "weighted": weighted,
        "etf_usd_exposure": {},
        "total_usd_exposure": 0.0,
        "issues": [],
        "asset_classes": {},
        "equity_holdings": {},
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


def test_compute_exposure_pct_by_etf_is_share_of_the_sector_not_the_portfolio(
    weighted_two_sectors: list[ExposureBySymbol],
) -> None:
    ctx = make_context(weighted_two_sectors)
    result = {s["sector"]: s for s in compute(ctx)["sectors"]}

    # Technology: VOO=550 (400+150), QQQ=200, sector total=750.
    assert result["Technology"]["exposure_pct_by_etf"] == pytest.approx({"VOO": 73.33, "QQQ": 26.67}, abs=0.01)


def test_compute_percent_adds_up_to_100(
    weighted_two_sectors: list[ExposureBySymbol],
) -> None:
    ctx = make_context(weighted_two_sectors)
    result = compute(ctx)["sectors"]

    assert sum(s["percent"] for s in result) == pytest.approx(100.0)


# --- concentration_level --------------------------------------------------
#
# Fair share is computed over the sectors actually PRESENT (not the 11 known
# ones): total_exposure / number of distinct sectors in this portfolio.


def test_compute_concentration_level_high_at_2x_fair_share() -> None:
    # 3 sectors present, total 300 -> fair share 100. Technology=200 is 2x that.
    weighted = [
        make_exposure("NVDA", "Technology", 200.0, {"VOO": 200.0}),
        make_exposure("JPM", "Financial Services", 50.0, {"SPY": 50.0}),
        make_exposure("XOM", "Energy", 50.0, {"SPY": 50.0}),
    ]
    ctx = make_context(weighted)
    result = {s["sector"]: s for s in compute(ctx)["sectors"]}

    assert result["Technology"]["concentration_level"] == "high"


def test_compute_concentration_level_moderate_at_1_5x_fair_share() -> None:
    # 3 sectors present, total 300 -> fair share 100. Technology=150 is 1.5x that.
    weighted = [
        make_exposure("NVDA", "Technology", 150.0, {"VOO": 150.0}),
        make_exposure("JPM", "Financial Services", 75.0, {"SPY": 75.0}),
        make_exposure("XOM", "Energy", 75.0, {"SPY": 75.0}),
    ]
    ctx = make_context(weighted)
    result = {s["sector"]: s for s in compute(ctx)["sectors"]}

    assert result["Technology"]["concentration_level"] == "moderate"


def test_compute_concentration_level_normal_when_evenly_split() -> None:
    weighted = [
        make_exposure("NVDA", "Technology", 100.0, {"VOO": 100.0}),
        make_exposure("JPM", "Financial Services", 100.0, {"SPY": 100.0}),
        make_exposure("XOM", "Energy", 100.0, {"SPY": 100.0}),
    ]
    ctx = make_context(weighted)
    result = compute(ctx)["sectors"]

    assert all(s["concentration_level"] == "normal" for s in result)


def test_compute_concentration_level_normal_when_only_one_sector() -> None:
    # N=1: fair share == the sector's own exposure, ratio is always 1.
    weighted = [make_exposure("NVDA", "Technology", 999.0, {"VOO": 999.0})]
    ctx = make_context(weighted)
    result = compute(ctx)["sectors"]

    assert result[0]["concentration_level"] == "normal"


def test_compute_concentration_level_normal_when_total_exposure_is_zero() -> None:
    weighted = [make_exposure("NVDA", "Technology", 0.0, {})]
    ctx = make_context(weighted)
    result = compute(ctx)["sectors"]

    assert result[0]["concentration_level"] == "normal"


# --- sorted by percent descending -----------------------------------------


def test_compute_sectors_are_sorted_by_percent_descending() -> None:
    weighted = [
        make_exposure("JPM", "Financial Services", 100.0, {"SPY": 100.0}),
        make_exposure("XOM", "Energy", 500.0, {"SPY": 500.0}),
        make_exposure("NVDA", "Technology", 300.0, {"VOO": 300.0}),
    ]
    ctx = make_context(weighted)
    result = compute(ctx)["sectors"]

    assert [s["sector"] for s in result] == ["Energy", "Technology", "Financial Services"]


# --- missing_sectors -------------------------------------------------------


def test_compute_missing_sectors_lists_the_known_sectors_with_zero_exposure(
    weighted_two_sectors: list[ExposureBySymbol],
) -> None:
    # weighted_two_sectors only has Technology and Financial Services.
    ctx = make_context(weighted_two_sectors)
    result = compute(ctx)

    present = {s["sector"] for s in result["sectors"]}
    assert present == {"Technology", "Financial Services"}
    assert "Technology" not in result["missing_sectors"]
    assert "Financial Services" not in result["missing_sectors"]
    assert "Healthcare" in result["missing_sectors"]
    assert "Real Estate" in result["missing_sectors"]
    assert len(result["missing_sectors"]) == 9  # 11 known - 2 present


def test_compute_missing_sectors_is_empty_when_all_11_are_present() -> None:
    from app.metrics.sector_exposure import KNOWN_SECTORS

    weighted = [
        make_exposure(f"SYM{i}", sector, 100.0, {"VOO": 100.0})
        for i, sector in enumerate(KNOWN_SECTORS)
    ]
    ctx = make_context(weighted)
    result = compute(ctx)

    assert result["missing_sectors"] == []


def test_compute_unknown_sector_does_not_count_as_a_known_sector_present() -> None:
    # A symbol yfinance couldn't classify (sector="Unknown") shouldn't make
    # "Unknown" disappear from missing_sectors — it isn't one of the 11 to
    # begin with, so it has no effect on the coverage check either way.
    weighted = [make_exposure("XYZ", "Unknown", 100.0, {"VOO": 100.0})]
    ctx = make_context(weighted)
    result = compute(ctx)

    assert "Unknown" not in result["missing_sectors"]
    assert len(result["missing_sectors"]) == 11


@pytest.mark.parametrize("placeholder", ["Unknown", "Unavailable"])
def test_compute_placeholder_sector_takes_no_fair_share_slot_and_is_never_flagged(placeholder: str) -> None:
    # Two real sectors plus a placeholder bucket of 400 (total 600). Counted as a
    # sector, the fair share would be 200 and the bucket (2x) would be "high".
    weighted = [
        make_exposure("AAA", "Technology", 100.0, {"VOO": 100.0}),
        make_exposure("BBB", "Utilities", 100.0, {"VOO": 100.0}),
        make_exposure("CCC", placeholder, 400.0, {"VOO": 400.0}),
    ]

    result = {s["sector"]: s for s in compute(make_context(weighted))["sectors"]}

    assert result[placeholder]["concentration_level"] == "normal"
    # fair share = 600 / 2 real sectors = 300; Technology (100) is below it
    assert result["Technology"]["concentration_level"] == "normal"
    assert result[placeholder]["percent"] == pytest.approx(66.67)
