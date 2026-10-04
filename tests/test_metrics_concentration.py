import pytest

from app.metrics.concentration import compute
from app.metrics.context import MetricContext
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


def make_context(
    weighted: list[ExposureBySymbol],
    etf_usd_exposure: dict[str, float],
) -> MetricContext:
    return {
        "holdings": [],
        "weighted": weighted,
        "etf_usd_exposure": etf_usd_exposure,
        "total_usd_exposure": sum(etf_usd_exposure.values()),
        "issues": [],
        "asset_classes": {},
        "equity_holdings": {},
    }


def make_many_exposures(n: int) -> list[ExposureBySymbol]:
    # Descending total_exposure by construction, so sort order == symbol order.
    return [make_exposure(f"SYM{i}", "Technology", float(1000 - i), {"VOO": float(1000 - i)}) for i in range(n)]


# --- sort by raw total_exposure, not etf_count ------------------------------


def test_compute_sorts_by_raw_total_exposure_not_etf_count() -> None:
    weighted = [
        # etf_count=3 but small total_exposure
        make_exposure("AAA", "Technology", 100.0, {"VOO": 40.0, "QQQ": 30.0, "SPY": 30.0}),
        # etf_count=1 but much larger total_exposure — should still rank first
        make_exposure("BBB", "Technology", 500.0, {"VOO": 500.0}),
    ]
    ctx = make_context(weighted, {"VOO": 540.0, "QQQ": 30.0, "SPY": 30.0})

    result = compute(ctx)

    symbols = [h["symbol"] for h in result["concentration"]["holdings"]]
    assert symbols == ["BBB", "AAA"]


def test_compute_etf_count_reflects_number_of_contributing_etfs() -> None:
    weighted = [make_exposure("AAA", "Technology", 100.0, {"VOO": 40.0, "QQQ": 30.0, "SPY": 30.0})]
    ctx = make_context(weighted, {"VOO": 40.0, "QQQ": 30.0, "SPY": 30.0})

    result = compute(ctx)

    assert result["concentration"]["holdings"][0]["etf_count"] == 3


# --- TOP_N=20 boundary --------------------------------------------------


def test_compute_top_n_boundary_with_19_holdings_has_empty_rest() -> None:
    ctx = make_context(make_many_exposures(19), {"VOO": 1.0})

    result = compute(ctx)

    assert len(result["top_holdings_chart"]["top"]) == 19
    assert result["top_holdings_chart"]["rest"] == {"total_exposure": 0.0, "pct_of_portfolio": 0.0, "count": 0}


def test_compute_top_n_boundary_with_20_holdings_has_empty_rest() -> None:
    ctx = make_context(make_many_exposures(20), {"VOO": 1.0})

    result = compute(ctx)

    assert len(result["top_holdings_chart"]["top"]) == 20
    assert result["top_holdings_chart"]["rest"]["count"] == 0


def test_compute_top_n_boundary_with_21_holdings_puts_one_in_rest() -> None:
    ctx = make_context(make_many_exposures(21), {"VOO": 1.0})

    result = compute(ctx)

    top_symbols = [h["symbol"] for h in result["top_holdings_chart"]["top"]]
    assert top_symbols == [f"SYM{i}" for i in range(20)]
    assert result["top_holdings_chart"]["rest"]["count"] == 1
    assert result["top_holdings_chart"]["rest"]["total_exposure"] == pytest.approx(980.0)


# --- top_holdings_chart carries the same overweight level as holdings ------


def test_compute_top_holdings_chart_entry_carries_portfolio_overweight_level() -> None:
    weighted = [
        make_exposure("AAA", "Technology", 900.0, {"VOO": 900.0}),
        make_exposure("BBB", "Utilities", 100.0, {"VOO": 100.0}),
        make_exposure("CCC", "Energy", 100.0, {"VOO": 100.0}),
        make_exposure("DDD", "Healthcare", 100.0, {"VOO": 100.0}),
    ]
    ctx = make_context(weighted, {"VOO": 1200.0})

    result = compute(ctx)
    holdings_level = {h["symbol"]: h["portfolio_overweight_level"] for h in result["concentration"]["holdings"]}
    chart_level = {e["symbol"]: e["portfolio_overweight_level"] for e in result["top_holdings_chart"]["top"]}

    assert holdings_level == chart_level
    assert chart_level["AAA"] == "high"


@pytest.mark.parametrize("placeholder", ["Unknown", "Unavailable"])
def test_compute_sector_overweight_level_is_normal_for_sectorless_holdings(placeholder: str) -> None:
    # The placeholder groups unrelated companies; AAA would be "moderate" in a real
    # sector (1000 vs a fair share of ~340), but it is not a sector (#30).
    weighted = [
        make_exposure("AAA", placeholder, 1000.0, {"VOO": 1000.0}),
        make_exposure("BBB", placeholder, 10.0, {"VOO": 10.0}),
        make_exposure("CCC", placeholder, 10.0, {"VOO": 10.0}),
        make_exposure("DDD", "Technology", 100.0, {"VOO": 100.0}),
    ]
    ctx = make_context(weighted, {"VOO": 1120.0})

    result = compute(ctx)
    by_symbol = {h["symbol"]: h for h in result["concentration"]["holdings"]}

    assert by_symbol["AAA"]["sector_overweight_level"] == "normal"
    assert by_symbol["BBB"]["sector_overweight_level"] == "normal"


# --- zero total guard --------------------------------------------------


def test_compute_pct_of_portfolio_is_zero_when_total_usd_exposure_is_zero() -> None:
    weighted = [make_exposure("AAA", "Technology", 0.0, {"VOO": 0.0})]
    ctx = make_context(weighted, {"VOO": 0.0})

    result = compute(ctx)

    assert result["concentration"]["holdings"][0]["pct_of_portfolio"] == 0.0
    assert result["top_holdings_chart"]["rest"]["pct_of_portfolio"] == 0.0


# --- ties and empty input --------------------------------------------------


def test_compute_sort_is_stable_on_ties() -> None:
    weighted = [
        make_exposure("AAA", "Technology", 100.0, {"VOO": 100.0}),
        make_exposure("BBB", "Technology", 100.0, {"QQQ": 100.0}),
    ]
    ctx = make_context(weighted, {"VOO": 100.0, "QQQ": 100.0})

    result = compute(ctx)

    assert [h["symbol"] for h in result["concentration"]["holdings"]] == ["AAA", "BBB"]


def test_compute_empty_weighted_returns_all_zeroed_output() -> None:
    ctx = make_context([], {})

    result = compute(ctx)

    assert result["concentration"]["holdings"] == []
    assert result["top_holdings_chart"]["top"] == []
    assert result["top_holdings_chart"]["rest"] == {"total_exposure": 0.0, "pct_of_portfolio": 0.0, "count": 0}


# --- pct_of_sector --------------------------------------------------


def test_compute_pct_of_sector_is_share_within_own_sector_not_portfolio() -> None:
    weighted = [
        make_exposure("AAA", "Technology", 300.0, {"VOO": 300.0}),
        make_exposure("BBB", "Technology", 700.0, {"VOO": 700.0}),
        make_exposure("CCC", "Utilities", 1000.0, {"VOO": 1000.0}),
    ]
    ctx = make_context(weighted, {"VOO": 2000.0})

    result = compute(ctx)
    by_symbol = {h["symbol"]: h for h in result["concentration"]["holdings"]}

    # Technology sector totals 1000 (300 + 700) — independent of the 1000 in Utilities.
    assert by_symbol["AAA"]["pct_of_sector"] == pytest.approx(30.0)
    assert by_symbol["BBB"]["pct_of_sector"] == pytest.approx(70.0)
    # Alone in its sector: 100% of it, regardless of the portfolio total.
    assert by_symbol["CCC"]["pct_of_sector"] == pytest.approx(100.0)


# --- portfolio_overweight_level ------------------------------------------


def test_compute_portfolio_overweight_level_moderate_at_exactly_2x_fair_share() -> None:
    # 3 holdings, total 600 -> fair share 200. AAA=400 is exactly 2x that.
    weighted = [
        make_exposure("AAA", "Technology", 400.0, {"VOO": 400.0}),
        make_exposure("BBB", "Utilities", 100.0, {"VOO": 100.0}),
        make_exposure("CCC", "Energy", 100.0, {"VOO": 100.0}),
    ]
    ctx = make_context(weighted, {"VOO": 600.0})

    result = compute(ctx)
    by_symbol = {h["symbol"]: h for h in result["concentration"]["holdings"]}

    assert by_symbol["AAA"]["portfolio_overweight_level"] == "moderate"


def test_compute_portfolio_overweight_level_high_at_exactly_3x_fair_share() -> None:
    # 4 holdings, total 1200 -> fair share 300. AAA=900 is exactly 3x that.
    weighted = [
        make_exposure("AAA", "Technology", 900.0, {"VOO": 900.0}),
        make_exposure("BBB", "Utilities", 100.0, {"VOO": 100.0}),
        make_exposure("CCC", "Energy", 100.0, {"VOO": 100.0}),
        make_exposure("DDD", "Healthcare", 100.0, {"VOO": 100.0}),
    ]
    ctx = make_context(weighted, {"VOO": 1200.0})

    result = compute(ctx)
    by_symbol = {h["symbol"]: h for h in result["concentration"]["holdings"]}

    assert by_symbol["AAA"]["portfolio_overweight_level"] == "high"


def test_compute_portfolio_overweight_level_normal_when_evenly_split() -> None:
    weighted = [
        make_exposure("AAA", "Technology", 100.0, {"VOO": 100.0}),
        make_exposure("BBB", "Utilities", 100.0, {"VOO": 100.0}),
    ]
    ctx = make_context(weighted, {"VOO": 200.0})

    result = compute(ctx)
    by_symbol = {h["symbol"]: h for h in result["concentration"]["holdings"]}

    assert by_symbol["AAA"]["portfolio_overweight_level"] == "normal"
    assert by_symbol["BBB"]["portfolio_overweight_level"] == "normal"


def test_compute_portfolio_overweight_level_normal_when_only_one_holding() -> None:
    # N=1: fair share == the holding's own exposure, ratio is always 1.
    weighted = [make_exposure("AAA", "Technology", 999.0, {"VOO": 999.0})]
    ctx = make_context(weighted, {"VOO": 999.0})

    result = compute(ctx)

    assert result["concentration"]["holdings"][0]["portfolio_overweight_level"] == "normal"


# --- sector_overweight_level ------------------------------------------


def test_compute_sector_overweight_level_uses_sector_fair_share_not_portfolio() -> None:
    # Same numbers as the portfolio moderate-boundary test, but all in one sector
    # (Technology) plus a large, unrelated holding in a different sector that
    # must NOT affect this sector's fair share.
    weighted = [
        make_exposure("AAA", "Technology", 400.0, {"VOO": 400.0}),
        make_exposure("BBB", "Technology", 100.0, {"VOO": 100.0}),
        make_exposure("CCC", "Technology", 100.0, {"VOO": 100.0}),
        make_exposure("ZZZ", "Financial Services", 100_000.0, {"VOO": 100_000.0}),
    ]
    ctx = make_context(weighted, {"VOO": 100_600.0})

    result = compute(ctx)
    by_symbol = {h["symbol"]: h for h in result["concentration"]["holdings"]}

    assert by_symbol["AAA"]["sector_overweight_level"] == "moderate"
    # ZZZ dwarfs the portfolio total but is irrelevant to Technology's own fair share.
    assert by_symbol["ZZZ"]["sector_overweight_level"] == "normal"


def test_compute_sector_overweight_level_normal_when_alone_in_its_sector() -> None:
    # AAA is the only Technology holding: sector fair share == its own exposure
    # (ratio 1), no matter how dominant it is over the rest of the portfolio.
    weighted = [
        make_exposure("AAA", "Technology", 999_000.0, {"VOO": 999_000.0}),
        make_exposure("BBB", "Utilities", 1_000.0, {"VOO": 1_000.0}),
    ]
    ctx = make_context(weighted, {"VOO": 1_000_000.0})

    result = compute(ctx)

    aaa = next(h for h in result["concentration"]["holdings"] if h["symbol"] == "AAA")
    assert aaa["sector_overweight_level"] == "normal"


# --- zero total guard (pct_of_sector + overweight levels) -----------------


def test_compute_pct_of_sector_and_overweight_levels_are_safe_when_total_exposure_is_zero() -> None:
    weighted = [make_exposure("AAA", "Technology", 0.0, {"VOO": 0.0})]
    ctx = make_context(weighted, {"VOO": 0.0})

    result = compute(ctx)
    holding = result["concentration"]["holdings"][0]

    assert holding["pct_of_sector"] == 0.0
    assert holding["portfolio_overweight_level"] == "normal"
    assert holding["sector_overweight_level"] == "normal"
