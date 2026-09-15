from typing import NoReturn

import pytest

import app.metrics.expense_ratio as expense_ratio_module
from app.metrics.context import MetricContext
from app.metrics.expense_ratio import compute
from app.types import FundOperationsRaw


def make_raw(expense_ratio_pct: float) -> FundOperationsRaw:
    return {"expense_ratio_pct": expense_ratio_pct}


def make_context(etf_usd_exposure: dict[str, float]) -> MetricContext:
    return {
        "portfolio": [],
        "holdings": [],
        "weighted": [],
        "etf_usd_exposure": etf_usd_exposure,
        "total_usd_exposure": sum(etf_usd_exposure.values()),
        "excluded": [],
    }


def _raise_value_error(*args: object, **kwargs: object) -> NoReturn:
    raise ValueError("no se pudo obtener expense ratio")


def test_compute_annual_cost_usd_is_usd_exposure_times_expense_ratio_pct(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(expense_ratio_module, "get_fund_operations", lambda etf: make_raw(0.33))
    ctx = make_context({"VOO": 10000.0})

    result = compute(ctx)

    entry = result["expense_ratio"]["by_etf"][0]
    assert entry["annual_cost_usd"] == pytest.approx(round(10000.0 * 0.33 / 100, 2))


def test_compute_skips_etf_whose_fetch_fails_but_keeps_the_rest(monkeypatch: pytest.MonkeyPatch) -> None:
    raw_by_etf = {"A": make_raw(0.5)}

    def fake_get_fund_operations(etf: str) -> FundOperationsRaw:
        if etf not in raw_by_etf:
            raise ValueError("no data")
        return raw_by_etf[etf]

    monkeypatch.setattr(expense_ratio_module, "get_fund_operations", fake_get_fund_operations)
    ctx = make_context({"A": 100.0, "BAD": 50.0})

    result = compute(ctx)

    assert [e["etf"] for e in result["expense_ratio"]["by_etf"]] == ["A"]


def test_compute_raises_when_every_etf_fetch_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(expense_ratio_module, "get_fund_operations", _raise_value_error)
    ctx = make_context({"BAD": 50.0})

    with pytest.raises(ValueError, match="No se pudo obtener expense ratio para ningún ETF del portfolio"):
        compute(ctx)


def test_compute_portfolio_weighted_avg_pct_is_zero_when_total_usd_is_zero(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(expense_ratio_module, "get_fund_operations", lambda etf: make_raw(0.5))
    ctx = make_context({"A": 0.0})

    result = compute(ctx)

    assert result["expense_ratio"]["portfolio_weighted_avg_pct"] == 0.0
