import pytest

from app.metrics.concentration import compute
from app.metrics.context import MetricContext
from app.types import ExposureBySymbol


def make_exposure(
    symbol: str,
    sector: str,
    total_exposure: float,
    exposure_by_etf: dict[str, float],
) -> ExposureBySymbol:
    return {
        "symbol": symbol,
        "name": symbol,
        "sector": sector,
        "total_exposure": total_exposure,
        "exposure_by_etf": exposure_by_etf,
    }


def make_context(
    weighted: list[ExposureBySymbol],
    etf_usd_exposure: dict[str, float],
) -> MetricContext:
    return {
        "portfolio": [],
        "holdings": [],
        "weighted": weighted,
        "etf_usd_exposure": etf_usd_exposure,
        "total_usd_exposure": sum(etf_usd_exposure.values()),
        "excluded": [],
        "asset_classes": {},
        "equity_holdings": {},
        "fund_operations": {},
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


# --- threshold_pct --------------------------------------------------


def test_compute_threshold_pct_is_always_none() -> None:
    weighted = [make_exposure("AAA", "Technology", 100.0, {"VOO": 100.0})]
    ctx = make_context(weighted, {"VOO": 100.0})

    result = compute(ctx)

    assert result["concentration"]["threshold_pct"] is None
