from typing import NoReturn

import pytest

import app.metrics.asset_class as asset_class_module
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
    raise ValueError("no se pudo obtener asset classes")


# --- the 3 rankings don't mix with each other --------------------------------


def test_compute_bond_cash_and_preferred_rankings_are_independent(monkeypatch: pytest.MonkeyPatch) -> None:
    raw_by_etf = {
        "A": make_raw(0.0, 50.0, 10.0, 90.0),
        "B": make_raw(0.0, 10.0, 50.0, 10.0),
    }
    monkeypatch.setattr(asset_class_module, "get_asset_classes", lambda etf: raw_by_etf[etf])
    ctx = make_context({"A": 100.0, "B": 100.0})

    result = compute(ctx)

    assert result["asset_class"]["bond_ranking"] == ["A", "B"]
    assert result["asset_class"]["cash_ranking"] == ["B", "A"]
    assert result["asset_class"]["preferred_ranking"] == ["A", "B"]


def test_compute_bond_ranking_is_by_dollar_amount_not_percent(monkeypatch: pytest.MonkeyPatch) -> None:
    # SMALL has a higher bond_pct but a much smaller position: BIG's bond_usd
    # (1000 * 10% = 100) beats SMALL's (100 * 90% = 90) despite the lower %.
    raw_by_etf = {
        "SMALL": make_raw(0.0, 90.0, 0.0, 0.0),
        "BIG": make_raw(0.0, 10.0, 0.0, 0.0),
    }
    monkeypatch.setattr(asset_class_module, "get_asset_classes", lambda etf: raw_by_etf[etf])
    ctx = make_context({"SMALL": 100.0, "BIG": 1000.0})

    result = compute(ctx)

    assert result["asset_class"]["bond_ranking"] == ["BIG", "SMALL"]


def test_compute_cash_ranking_is_by_dollar_amount_not_percent(monkeypatch: pytest.MonkeyPatch) -> None:
    raw_by_etf = {
        "SMALL": make_raw(0.0, 0.0, 90.0, 0.0),
        "BIG": make_raw(0.0, 0.0, 10.0, 0.0),
    }
    monkeypatch.setattr(asset_class_module, "get_asset_classes", lambda etf: raw_by_etf[etf])
    ctx = make_context({"SMALL": 100.0, "BIG": 1000.0})

    result = compute(ctx)

    assert result["asset_class"]["cash_ranking"] == ["BIG", "SMALL"]


def test_compute_preferred_ranking_is_by_dollar_amount_not_percent(monkeypatch: pytest.MonkeyPatch) -> None:
    raw_by_etf = {
        "SMALL": make_raw(0.0, 0.0, 0.0, 90.0),
        "BIG": make_raw(0.0, 0.0, 0.0, 10.0),
    }
    monkeypatch.setattr(asset_class_module, "get_asset_classes", lambda etf: raw_by_etf[etf])
    ctx = make_context({"SMALL": 100.0, "BIG": 1000.0})

    result = compute(ctx)

    assert result["asset_class"]["preferred_ranking"] == ["BIG", "SMALL"]


# --- stock_pct has no ranking or _usd field ---------------------------------


def test_compute_by_etf_entry_has_no_stock_usd_and_no_stock_ranking_exists(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(asset_class_module, "get_asset_classes", lambda etf: make_raw(70.0, 10.0, 10.0, 10.0))
    ctx = make_context({"A": 100.0})

    result = compute(ctx)

    entry = result["asset_class"]["by_etf"][0]
    assert "stock_usd" not in entry
    assert "stock_ranking" not in result["asset_class"]


# --- per-ETF failure tolerance / all-fail -----------------------------------


def test_compute_skips_etf_whose_fetch_fails_but_keeps_the_rest(monkeypatch: pytest.MonkeyPatch) -> None:
    raw_by_etf = {"A": make_raw(70.0, 10.0, 10.0, 10.0)}

    def fake_get_asset_classes(etf: str) -> AssetClassRaw:
        if etf not in raw_by_etf:
            raise ValueError("no data")
        return raw_by_etf[etf]

    monkeypatch.setattr(asset_class_module, "get_asset_classes", fake_get_asset_classes)
    ctx = make_context({"A": 100.0, "BAD": 50.0})

    result = compute(ctx)

    assert [e["etf"] for e in result["asset_class"]["by_etf"]] == ["A"]


def test_compute_raises_when_every_etf_fetch_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(asset_class_module, "get_asset_classes", _raise_value_error)
    ctx = make_context({"BAD": 50.0})

    with pytest.raises(ValueError, match="No se pudo obtener asset classes para ningún ETF del portfolio"):
        compute(ctx)


# --- zero total_usd guard ----------------------------------------------


def test_compute_portfolio_weighted_avg_is_zero_when_total_usd_is_zero(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(asset_class_module, "get_asset_classes", lambda etf: make_raw(70.0, 10.0, 10.0, 10.0))
    ctx = make_context({"A": 0.0})

    result = compute(ctx)

    assert result["asset_class"]["portfolio"] == {
        "stock_pct": 0.0,
        "bond_pct": 0.0,
        "cash_pct": 0.0,
        "preferred_pct": 0.0,
    }
