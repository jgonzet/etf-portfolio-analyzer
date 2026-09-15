from typing import NoReturn

import pytest

import app.metrics.valuation as valuation_module
from app.metrics.context import MetricContext
from app.metrics.valuation import compute
from app.types import EquityHoldingsRaw


def make_raw(pe: float, pb: float, ps: float, pcf: float) -> EquityHoldingsRaw:
    return {"pe": pe, "pb": pb, "ps": ps, "pcf": pcf}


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
    raise ValueError("no se pudo obtener valuation")


# --- spread is independent per metric ---------------------------------


def test_compute_spread_names_a_different_etf_per_metric(monkeypatch: pytest.MonkeyPatch) -> None:
    raw_by_etf = {
        "A": make_raw(pe=10.0, pb=50.0, ps=5.0, pcf=5.0),
        "B": make_raw(pe=50.0, pb=10.0, ps=5.0, pcf=5.0),
        "C": make_raw(pe=30.0, pb=30.0, ps=5.0, pcf=5.0),
    }
    monkeypatch.setattr(valuation_module, "get_equity_holdings", lambda etf: raw_by_etf[etf])
    ctx = make_context({"A": 100.0, "B": 100.0, "C": 100.0})

    result = compute(ctx)

    spread = result["valuation"]["spread"]
    assert spread["pe"]["min"]["etf"] == "A"
    assert spread["pe"]["max"]["etf"] == "B"
    assert spread["pe"]["delta"] == pytest.approx(40.0)
    assert spread["pb"]["min"]["etf"] == "B"
    assert spread["pb"]["max"]["etf"] == "A"
    assert spread["pb"]["delta"] == pytest.approx(40.0)


# --- single ETF -----------------------------------------------------------


def test_compute_single_etf_has_zero_delta_on_every_metric(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(valuation_module, "get_equity_holdings", lambda etf: make_raw(10.0, 20.0, 30.0, 40.0))
    ctx = make_context({"A": 100.0})

    result = compute(ctx)

    spread = result["valuation"]["spread"]
    for metric in ("pe", "pb", "ps", "pcf"):
        assert spread[metric]["min"]["etf"] == "A"
        assert spread[metric]["max"]["etf"] == "A"
        assert spread[metric]["delta"] == 0.0


# --- tie behavior --------------------------------------------------------


def test_compute_tie_on_a_metric_picks_first_etf_in_by_etf_order(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(valuation_module, "get_equity_holdings", lambda etf: make_raw(10.0, 10.0, 10.0, 10.0))
    ctx = make_context({"A": 100.0, "B": 100.0})

    result = compute(ctx)

    pe_spread = result["valuation"]["spread"]["pe"]
    assert pe_spread["min"]["etf"] == "A"
    assert pe_spread["max"]["etf"] == "A"


# --- per-ETF failure tolerance / all-fail -----------------------------------


def test_compute_skips_etf_whose_fetch_fails_but_keeps_the_rest(monkeypatch: pytest.MonkeyPatch) -> None:
    raw_by_etf = {"A": make_raw(10.0, 20.0, 30.0, 40.0)}

    def fake_get_equity_holdings(etf: str) -> EquityHoldingsRaw:
        if etf not in raw_by_etf:
            raise ValueError("no data")
        return raw_by_etf[etf]

    monkeypatch.setattr(valuation_module, "get_equity_holdings", fake_get_equity_holdings)
    ctx = make_context({"A": 100.0, "BAD": 50.0})

    result = compute(ctx)

    assert [e["etf"] for e in result["valuation"]["by_etf"]] == ["A"]


def test_compute_raises_when_every_etf_fetch_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(valuation_module, "get_equity_holdings", _raise_value_error)
    ctx = make_context({"BAD": 50.0})

    with pytest.raises(ValueError, match="No se pudo obtener valuation para ningún ETF del portfolio"):
        compute(ctx)


# --- zero total_usd guard ----------------------------------------------


def test_compute_portfolio_weighted_is_zero_when_total_usd_is_zero(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(valuation_module, "get_equity_holdings", lambda etf: make_raw(10.0, 20.0, 30.0, 40.0))
    ctx = make_context({"A": 0.0})

    result = compute(ctx)

    assert result["valuation"]["portfolio_weighted"] == {"pe": 0.0, "pb": 0.0, "ps": 0.0, "pcf": 0.0}
