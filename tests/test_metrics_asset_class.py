import pytest

from app.metrics.asset_class import compute
from app.metrics.context import MetricContext
from app.types import AssetClassRaw


def make_raw(stock_pct: float, bond_pct: float, cash_pct: float, preferred_pct: float) -> AssetClassRaw:
    return {
        "stock_pct": stock_pct,
        "bond_pct": bond_pct,
        "cash_pct": cash_pct,
        "preferred_pct": preferred_pct,
    }


def make_context(
    etf_usd_exposure: dict[str, float], asset_classes: dict[str, AssetClassRaw]
) -> MetricContext:
    return {
        "portfolio": [],
        "holdings": [],
        "weighted": [],
        "etf_usd_exposure": etf_usd_exposure,
        "total_usd_exposure": sum(etf_usd_exposure.values()),
        "excluded": [],
        "asset_classes": asset_classes,
        "equity_holdings": {},
        "fund_operations": {},
    }


# --- the 3 category breakdowns don't mix with each other ---------------------


def test_compute_bond_cash_and_preferred_breakdowns_are_independent() -> None:
    raw_by_etf = {
        "A": make_raw(0.0, 50.0, 10.0, 90.0),
        "B": make_raw(0.0, 10.0, 50.0, 10.0),
    }
    ctx = make_context({"A": 100.0, "B": 100.0}, raw_by_etf)

    result = compute(ctx)

    def top_etfs(breakdown: str) -> list[str]:
        return [e["etf"] for e in result["asset_class"][breakdown]["top"]]

    assert top_etfs("bond_breakdown") == ["A", "B"]
    assert top_etfs("cash_breakdown") == ["B", "A"]
    assert top_etfs("preferred_breakdown") == ["A", "B"]


def test_compute_bond_breakdown_is_ordered_by_dollar_amount_not_percent() -> None:
    # SMALL has a higher bond_pct but a much smaller position: BIG's bond_usd
    # (1000 * 10% = 100) beats SMALL's (100 * 90% = 90) despite the lower %.
    raw_by_etf = {
        "SMALL": make_raw(0.0, 90.0, 0.0, 0.0),
        "BIG": make_raw(0.0, 10.0, 0.0, 0.0),
    }
    ctx = make_context({"SMALL": 100.0, "BIG": 1000.0}, raw_by_etf)

    result = compute(ctx)

    top = result["asset_class"]["bond_breakdown"]["top"]
    assert [e["etf"] for e in top] == ["BIG", "SMALL"]
    assert top[0]["usd"] == pytest.approx(100.0)
    assert top[1]["usd"] == pytest.approx(90.0)
    # BIG=100, SMALL=90, category total=190 -> BIG is ~52.6%, SMALL ~47.4%.
    assert top[0]["pct_of_category"] == pytest.approx(52.63, abs=0.01)
    assert top[1]["pct_of_category"] == pytest.approx(47.37, abs=0.01)


def test_compute_cash_breakdown_is_ordered_by_dollar_amount_not_percent() -> None:
    raw_by_etf = {
        "SMALL": make_raw(0.0, 0.0, 90.0, 0.0),
        "BIG": make_raw(0.0, 0.0, 10.0, 0.0),
    }
    ctx = make_context({"SMALL": 100.0, "BIG": 1000.0}, raw_by_etf)

    result = compute(ctx)

    top_etfs = [e["etf"] for e in result["asset_class"]["cash_breakdown"]["top"]]
    assert top_etfs == ["BIG", "SMALL"]


def test_compute_preferred_breakdown_is_ordered_by_dollar_amount_not_percent() -> None:
    raw_by_etf = {
        "SMALL": make_raw(0.0, 0.0, 0.0, 90.0),
        "BIG": make_raw(0.0, 0.0, 0.0, 10.0),
    }
    ctx = make_context({"SMALL": 100.0, "BIG": 1000.0}, raw_by_etf)

    result = compute(ctx)

    top_etfs = [e["etf"] for e in result["asset_class"]["preferred_breakdown"]["top"]]
    assert top_etfs == ["BIG", "SMALL"]


# --- top 5 + rest boundary ---------------------------------------------


def test_compute_category_breakdown_with_6_etfs_puts_the_smallest_one_in_rest() -> None:
    # 6 ETFs, all with the same usd_exposure but decreasing bond_pct, so
    # ranking by bond_usd is unambiguous: F is the smallest and falls to rest.
    raw_by_etf = {
        letter: make_raw(0.0, pct, 0.0, 0.0)
        for letter, pct in zip("ABCDEF", [60.0, 50.0, 40.0, 30.0, 20.0, 10.0])
    }
    ctx = make_context({letter: 100.0 for letter in "ABCDEF"}, raw_by_etf)

    result = compute(ctx)

    breakdown = result["asset_class"]["bond_breakdown"]
    assert [e["etf"] for e in breakdown["top"]] == ["A", "B", "C", "D", "E"]
    assert breakdown["rest"]["count"] == 1
    assert breakdown["rest"]["usd"] == pytest.approx(10.0)  # F: 100 * 10%
    # Total bond_usd across all 6: 60+50+40+30+20+10 = 210. F's share: 10/210.
    assert breakdown["rest"]["pct_of_category"] == pytest.approx(4.76, abs=0.01)


def test_compute_category_breakdown_with_5_or_fewer_etfs_has_empty_rest() -> None:
    raw_by_etf = {letter: make_raw(0.0, 10.0, 0.0, 0.0) for letter in "ABCDE"}
    ctx = make_context({letter: 100.0 for letter in "ABCDE"}, raw_by_etf)

    result = compute(ctx)

    breakdown = result["asset_class"]["bond_breakdown"]
    assert len(breakdown["top"]) == 5
    assert breakdown["rest"] == {"usd": 0.0, "pct_of_category": 0.0, "count": 0}


# --- stock_pct has no breakdown or _usd field --------------------------------


def test_compute_by_etf_entry_has_no_stock_usd_and_no_stock_breakdown_exists() -> None:
    ctx = make_context({"A": 100.0}, {"A": make_raw(70.0, 10.0, 10.0, 10.0)})

    result = compute(ctx)

    entry = result["asset_class"]["by_etf"][0]
    assert "stock_usd" not in entry
    assert "stock_breakdown" not in result["asset_class"]


# --- per-ETF gaps in ctx["asset_classes"] / all-missing -----------------------


def test_compute_skips_etf_missing_from_asset_classes_but_keeps_the_rest() -> None:
    ctx = make_context({"A": 100.0, "BAD": 50.0}, {"A": make_raw(70.0, 10.0, 10.0, 10.0)})

    result = compute(ctx)

    assert [e["etf"] for e in result["asset_class"]["by_etf"]] == ["A"]


def test_compute_raises_when_no_etf_has_asset_classes() -> None:
    ctx = make_context({"BAD": 50.0}, {})

    with pytest.raises(ValueError, match="No se pudo obtener asset classes para ningún ETF del portfolio"):
        compute(ctx)


# --- zero total_usd guard ----------------------------------------------


def test_compute_portfolio_weighted_avg_is_zero_when_total_usd_is_zero() -> None:
    ctx = make_context({"A": 0.0}, {"A": make_raw(70.0, 10.0, 10.0, 10.0)})

    result = compute(ctx)

    assert result["asset_class"]["portfolio"] == {
        "stock_pct": 0.0,
        "bond_pct": 0.0,
        "cash_pct": 0.0,
        "preferred_pct": 0.0,
    }
