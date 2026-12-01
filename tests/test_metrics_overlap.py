import pytest

from app.metrics.context import MetricContext
from app.metrics.overlap import compute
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


# --- shared_holdings filter --------------------------------------------------


def test_compute_shared_holdings_excludes_symbols_held_by_only_one_etf() -> None:
    weighted = [
        make_exposure("NVDA", "Technology", 600.0, {"VOO": 400.0, "QQQ": 200.0}),
        make_exposure("MSFT", "Technology", 10000.0, {"VOO": 10000.0}),
    ]
    ctx = make_context(weighted, {"VOO": 10400.0, "QQQ": 200.0})

    result = compute(ctx)

    assert [h["symbol"] for h in result["overlap"]["shared_holdings"]] == ["NVDA"]


# --- retained_usd across N ETFs --------------------------------------------


def test_compute_retained_usd_no_double_counting_across_three_etfs() -> None:
    weighted = [make_exposure("NVDA", "Technology", 300.0, {"VOO": 100.0, "QQQ": 100.0, "SPY": 100.0})]
    ctx = make_context(weighted, {"VOO": 100.0, "QQQ": 100.0, "SPY": 100.0})

    result = compute(ctx)

    by_etf = {e["etf"]: e for e in result["overlap_by_etf"]}
    assert by_etf["VOO"]["retained_if_removed_usd"] == pytest.approx(100.0)
    assert by_etf["QQQ"]["retained_if_removed_usd"] == pytest.approx(100.0)
    assert by_etf["SPY"]["retained_if_removed_usd"] == pytest.approx(100.0)


def test_compute_overlap_by_etf_sort_is_stable_on_ties() -> None:
    weighted = [make_exposure("NVDA", "Technology", 300.0, {"VOO": 100.0, "QQQ": 100.0, "SPY": 100.0})]
    ctx = make_context(weighted, {"VOO": 100.0, "QQQ": 100.0, "SPY": 100.0})

    result = compute(ctx)

    assert [e["etf"] for e in result["overlap_by_etf"]] == ["VOO", "QQQ", "SPY"]


def test_compute_retained_usd_capped_by_own_contribution_when_others_cover_more() -> None:
    # VOO contributes little (50) to a symbol mostly held by QQQ (950): VOO's
    # retained coverage is capped at its own 50, not at what QQQ covers.
    weighted = [make_exposure("NVDA", "Technology", 1000.0, {"VOO": 50.0, "QQQ": 950.0})]
    ctx = make_context(weighted, {"VOO": 50.0, "QQQ": 950.0})

    result = compute(ctx)

    by_etf = {e["etf"]: e for e in result["overlap_by_etf"]}
    assert by_etf["VOO"]["retained_if_removed_usd"] == pytest.approx(50.0)


def test_compute_retained_usd_capped_by_others_coverage_when_own_contribution_is_larger() -> None:
    # QQQ contributes most (950) to a symbol where VOO only covers 50: QQQ's
    # retained coverage is capped at what VOO covers (50), not at its own 950.
    weighted = [make_exposure("NVDA", "Technology", 1000.0, {"VOO": 50.0, "QQQ": 950.0})]
    ctx = make_context(weighted, {"VOO": 50.0, "QQQ": 950.0})

    result = compute(ctx)

    by_etf = {e["etf"]: e for e in result["overlap_by_etf"]}
    assert by_etf["QQQ"]["retained_if_removed_usd"] == pytest.approx(50.0)


# --- zero usd_exposure guard -------------------------------------------------


def test_compute_retained_if_removed_pct_is_zero_when_usd_exposure_is_zero() -> None:
    weighted = [make_exposure("NVDA", "Technology", 600.0, {"VOO": 400.0, "QQQ": 200.0})]
    ctx = make_context(weighted, {"VOO": 0.0, "QQQ": 200.0})

    result = compute(ctx)

    voo = next(e for e in result["overlap_by_etf"] if e["etf"] == "VOO")
    assert voo["retained_if_removed_pct"] == 0.0
    assert voo["retained_if_removed_usd"] == pytest.approx(200.0)


# --- sort order ---------------------------------------------------------


def test_compute_overlap_by_etf_sorted_descending_by_retained_pct() -> None:
    weighted = [
        make_exposure("NVDA", "Technology", 400.0, {"VOO": 100.0, "QQQ": 300.0}),
        make_exposure("MSFT", "Technology", 50.0, {"SPY": 50.0}),
    ]
    # Insertion order (QQQ, VOO, SPY) deliberately doesn't match the expected
    # descending-by-pct order, to prove the sort isn't just preserving input order.
    ctx = make_context(weighted, {"QQQ": 300.0, "VOO": 100.0, "SPY": 50.0})

    result = compute(ctx)

    assert [e["etf"] for e in result["overlap_by_etf"]] == ["VOO", "QQQ", "SPY"]


# --- no overlap -----------------------------------------------------------


def test_compute_no_overlap_returns_empty_shared_holdings_and_zero_retained() -> None:
    weighted = [
        make_exposure("NVDA", "Technology", 400.0, {"VOO": 400.0}),
        make_exposure("MSFT", "Technology", 300.0, {"QQQ": 300.0}),
    ]
    ctx = make_context(weighted, {"VOO": 400.0, "QQQ": 300.0})

    result = compute(ctx)

    assert result["overlap"]["shared_holdings"] == []
    assert all(e["retained_if_removed_usd"] == 0.0 for e in result["overlap_by_etf"])
    assert all(e["retained_if_removed_pct"] == 0.0 for e in result["overlap_by_etf"])


# --- rounding ---------------------------------------------------------


def test_compute_rounds_shared_holdings_and_overlap_by_etf_to_two_decimals() -> None:
    weighted = [
        make_exposure(
            "NVDA", "Technology", 500.336999, {"VOO": 333.333333, "QQQ": 167.003666}
        )
    ]
    ctx = make_context(weighted, {"VOO": 333.333333, "QQQ": 167.003666})

    result = compute(ctx)

    shared = result["overlap"]["shared_holdings"][0]
    assert shared["total_exposure"] == round(500.336999, 2)
    assert shared["exposure_by_etf"] == {"VOO": round(333.333333, 2), "QQQ": round(167.003666, 2)}
    for entry in result["overlap_by_etf"]:
        assert entry["retained_if_removed_usd"] == round(entry["retained_if_removed_usd"], 2)
        assert entry["retained_if_removed_pct"] == round(entry["retained_if_removed_pct"], 2)


# --- exposure_pct_by_etf ------------------------------------------------


def test_compute_exposure_pct_by_etf_is_share_of_the_holding_not_the_portfolio() -> None:
    weighted = [make_exposure("NVDA", "Technology", 800.0, {"VOO": 600.0, "QQQ": 200.0})]
    ctx = make_context(weighted, {"VOO": 6000.0, "QQQ": 2000.0})

    result = compute(ctx)

    shared = result["overlap"]["shared_holdings"][0]
    assert shared["exposure_pct_by_etf"] == {"VOO": 75.0, "QQQ": 25.0}


# --- overall_overlap_pct -------------------------------------------------


def test_compute_overall_overlap_pct_is_share_of_portfolio_in_shared_holdings() -> None:
    weighted = [
        make_exposure("NVDA", "Technology", 300.0, {"VOO": 200.0, "QQQ": 100.0}),  # shared
        make_exposure("MSFT", "Technology", 700.0, {"VOO": 700.0}),  # not shared
    ]
    ctx = make_context(weighted, {"VOO": 900.0, "QQQ": 100.0})

    result = compute(ctx)

    # Shared total (NVDA) = 300, portfolio total = 1000 -> 30%.
    assert result["overlap"]["overall_overlap_pct"] == pytest.approx(30.0)


def test_compute_overall_overlap_pct_is_zero_with_no_overlap() -> None:
    weighted = [make_exposure("NVDA", "Technology", 400.0, {"VOO": 400.0})]
    ctx = make_context(weighted, {"VOO": 400.0})

    result = compute(ctx)

    assert result["overlap"]["overall_overlap_pct"] == 0.0


# --- above_portfolio_average ---------------------------------------------


def test_compute_above_portfolio_average_flags_etfs_over_the_overall_baseline() -> None:
    weighted = [
        make_exposure("NVDA", "Technology", 400.0, {"VOO": 200.0, "QQQ": 200.0}),
        make_exposure("MSFT", "Technology", 1000.0, {"SPY": 1000.0}),
    ]
    ctx = make_context(weighted, {"VOO": 200.0, "QQQ": 200.0, "SPY": 1000.0})

    result = compute(ctx)
    by_etf = {e["etf"]: e for e in result["overlap_by_etf"]}

    # VOO/QQQ are fully retained (100%) if removed, well above the portfolio
    # average; SPY has zero overlap (MSFT isn't shared with anyone).
    assert by_etf["VOO"]["above_portfolio_average"] is True
    assert by_etf["QQQ"]["above_portfolio_average"] is True
    assert by_etf["SPY"]["above_portfolio_average"] is False


def test_compute_above_portfolio_average_is_false_when_exactly_at_the_baseline() -> None:
    # A single ETF: its retained_if_removed_pct and overall_overlap_pct are
    # both necessarily 0 (nothing to be "above" of).
    weighted = [make_exposure("NVDA", "Technology", 100.0, {"VOO": 100.0})]
    ctx = make_context(weighted, {"VOO": 100.0})

    result = compute(ctx)

    assert result["overlap_by_etf"][0]["above_portfolio_average"] is False


def test_compute_shared_holdings_are_sorted_by_total_exposure_descending() -> None:
    weighted = [
        make_exposure("MSFT", "Technology", 100.0, {"VOO": 60.0, "QQQ": 40.0}),
        make_exposure("NVDA", "Technology", 900.0, {"VOO": 500.0, "QQQ": 400.0}),
        make_exposure("AMZN", "Consumer Cyclical", 300.0, {"VOO": 200.0, "QQQ": 100.0}),
    ]
    ctx = make_context(weighted, {"VOO": 5000.0, "QQQ": 2000.0})

    result = compute(ctx)

    assert [h["symbol"] for h in result["overlap"]["shared_holdings"]] == ["NVDA", "AMZN", "MSFT"]
