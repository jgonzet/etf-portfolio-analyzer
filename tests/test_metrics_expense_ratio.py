import pytest

from app.metrics.context import MetricContext
from app.metrics.expense_ratio import compute
from app.types import FundOperationsRaw


def make_raw(expense_ratio_pct: float) -> FundOperationsRaw:
    return {"expense_ratio_pct": expense_ratio_pct}


def make_context(
    etf_usd_exposure: dict[str, float], fund_operations: dict[str, FundOperationsRaw]
) -> MetricContext:
    return {
        "portfolio": [],
        "holdings": [],
        "weighted": [],
        "etf_usd_exposure": etf_usd_exposure,
        "total_usd_exposure": sum(etf_usd_exposure.values()),
        "excluded": [],
        "asset_classes": {},
        "equity_holdings": {},
        "fund_operations": fund_operations,
    }


def test_compute_annual_cost_usd_is_usd_exposure_times_expense_ratio_pct() -> None:
    ctx = make_context({"VOO": 10000.0}, {"VOO": make_raw(0.33)})

    result = compute(ctx)

    entry = result["expense_ratio"]["by_etf"][0]
    assert entry["annual_cost_usd"] == pytest.approx(round(10000.0 * 0.33 / 100, 2))


def test_compute_skips_etf_missing_from_fund_operations_but_keeps_the_rest() -> None:
    ctx = make_context({"A": 100.0, "BAD": 50.0}, {"A": make_raw(0.5)})

    result = compute(ctx)

    assert [e["etf"] for e in result["expense_ratio"]["by_etf"]] == ["A"]


def test_compute_raises_when_no_etf_has_fund_operations() -> None:
    ctx = make_context({"BAD": 50.0}, {})

    with pytest.raises(ValueError, match="No se pudo obtener expense ratio para ningún ETF del portfolio"):
        compute(ctx)


def test_compute_portfolio_weighted_avg_pct_is_zero_when_total_usd_is_zero() -> None:
    ctx = make_context({"A": 0.0}, {"A": make_raw(0.5)})

    result = compute(ctx)

    assert result["expense_ratio"]["portfolio_weighted_avg_pct"] == 0.0
