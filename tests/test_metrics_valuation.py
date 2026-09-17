import pytest

from app.metrics.context import MetricContext
from app.metrics.valuation import compute
from app.types import EquityHoldingsRaw, ExposureBySymbol


def make_raw(pe: float, pb: float, ps: float, pcf: float) -> EquityHoldingsRaw:
    return {"pe": pe, "pb": pb, "ps": ps, "pcf": pcf}


def make_exposure(
    symbol: str,
    sector: str,
    total_exposure: float,
    pe: float | None,
) -> ExposureBySymbol:
    return {
        "symbol": symbol,
        "name": symbol,
        "sector": sector,
        "pe": pe,
        "total_exposure": total_exposure,
        "exposure_by_etf": {},
    }


def make_context(
    etf_usd_exposure: dict[str, float],
    equity_holdings: dict[str, EquityHoldingsRaw],
    weighted: list[ExposureBySymbol] | None = None,
) -> MetricContext:
    return {
        "portfolio": [],
        "holdings": [],
        "weighted": weighted or [],
        "etf_usd_exposure": etf_usd_exposure,
        "total_usd_exposure": sum(etf_usd_exposure.values()),
        "excluded": [],
        "asset_classes": {},
        "equity_holdings": equity_holdings,
        "fund_operations": {},
    }


# --- spread is independent per metric ---------------------------------


def test_compute_spread_names_a_different_etf_per_metric() -> None:
    raw_by_etf = {
        "A": make_raw(pe=10.0, pb=50.0, ps=5.0, pcf=5.0),
        "B": make_raw(pe=50.0, pb=10.0, ps=5.0, pcf=5.0),
        "C": make_raw(pe=30.0, pb=30.0, ps=5.0, pcf=5.0),
    }
    ctx = make_context({"A": 100.0, "B": 100.0, "C": 100.0}, raw_by_etf)

    result = compute(ctx)

    spread = result["valuation"]["spread"]
    assert spread["pe"]["min"]["etf"] == "A"
    assert spread["pe"]["max"]["etf"] == "B"
    assert spread["pe"]["delta"] == pytest.approx(40.0)
    assert spread["pb"]["min"]["etf"] == "B"
    assert spread["pb"]["max"]["etf"] == "A"
    assert spread["pb"]["delta"] == pytest.approx(40.0)


# --- single ETF -----------------------------------------------------------


def test_compute_single_etf_has_zero_delta_on_every_metric() -> None:
    ctx = make_context({"A": 100.0}, {"A": make_raw(10.0, 20.0, 30.0, 40.0)})

    result = compute(ctx)

    spread = result["valuation"]["spread"]
    for metric in ("pe", "pb", "ps", "pcf"):
        assert spread[metric]["min"]["etf"] == "A"
        assert spread[metric]["max"]["etf"] == "A"
        assert spread[metric]["delta"] == 0.0


# --- tie behavior --------------------------------------------------------


def test_compute_tie_on_a_metric_picks_first_etf_in_by_etf_order() -> None:
    raw = make_raw(10.0, 10.0, 10.0, 10.0)
    ctx = make_context({"A": 100.0, "B": 100.0}, {"A": raw, "B": raw})

    result = compute(ctx)

    pe_spread = result["valuation"]["spread"]["pe"]
    assert pe_spread["min"]["etf"] == "A"
    assert pe_spread["max"]["etf"] == "A"


# --- per-ETF gaps in ctx["equity_holdings"] / all-missing -----------------------


def test_compute_skips_etf_missing_from_equity_holdings_but_keeps_the_rest() -> None:
    ctx = make_context({"A": 100.0, "BAD": 50.0}, {"A": make_raw(10.0, 20.0, 30.0, 40.0)})

    result = compute(ctx)

    assert [e["etf"] for e in result["valuation"]["by_etf"]] == ["A"]


def test_compute_raises_when_no_etf_has_equity_holdings() -> None:
    ctx = make_context({"BAD": 50.0}, {})

    with pytest.raises(ValueError, match="No se pudo obtener valuation para ningún ETF del portfolio"):
        compute(ctx)


# --- zero total_usd guard ----------------------------------------------


def test_compute_portfolio_weighted_is_zero_when_total_usd_is_zero() -> None:
    ctx = make_context({"A": 0.0}, {"A": make_raw(10.0, 20.0, 30.0, 40.0)})

    result = compute(ctx)

    assert result["valuation"]["portfolio_weighted"] == {"pe": 0.0, "pb": 0.0, "ps": 0.0, "pcf": 0.0}


# --- pe_distribution: bins --------------------------------------------


def _by_etf_ctx(weighted: list[ExposureBySymbol]) -> MetricContext:
    # by_etf/spread/portfolio_weighted need at least one ETF with equity_holdings
    # to not raise; these tests only care about the company-level pe fields.
    return make_context({"A": 100.0}, {"A": make_raw(10.0, 20.0, 30.0, 40.0)}, weighted)


def test_compute_pe_bins_are_5_wide_up_to_50_plus_an_overflow_bucket() -> None:
    ctx = _by_etf_ctx([])

    labels = [b["label"] for b in compute(ctx)["valuation"]["pe_distribution"]["bins"]]

    assert labels == [
        "< 5",
        "5-10",
        "10-15",
        "15-20",
        "20-25",
        "25-30",
        "30-35",
        "35-40",
        "40-45",
        "45-50",
        "50+",
    ]


def test_compute_pe_bins_respect_half_open_boundaries() -> None:
    weighted = [
        make_exposure("CHEAP", "Energy", 100.0, pe=4.99),  # < 5
        make_exposure("EDGE_LOW", "Utilities", 100.0, pe=5.0),  # 5-10 (inclusive at 5)
        make_exposure("MID", "Financial Services", 100.0, pe=9.99),  # 5-10
        make_exposure("EDGE_MID", "Financial Services", 100.0, pe=50.0),  # 50+ (inclusive at 50)
        make_exposure("EDGE_HIGH", "Technology", 100.0, pe=49.99),  # 45-50
    ]
    ctx = _by_etf_ctx(weighted)

    bins = {b["label"]: b["count"] for b in compute(ctx)["valuation"]["pe_distribution"]["bins"]}

    assert bins["< 5"] == 1
    assert bins["5-10"] == 2
    assert bins["45-50"] == 1
    assert bins["50+"] == 1


def test_compute_pe_bins_exclude_companies_without_pe() -> None:
    weighted = [
        make_exposure("HASPE", "Technology", 100.0, pe=20.0),
        make_exposure("NOPE", "Technology", 100.0, pe=None),
    ]
    ctx = _by_etf_ctx(weighted)

    result = compute(ctx)["valuation"]["pe_distribution"]

    assert sum(b["count"] for b in result["bins"]) == 1
    assert result["companies_with_pe"] == 1
    assert result["companies_without_pe"] == 1


# --- pe_distribution: median_pe ----------------------------------------


def test_compute_median_pe_with_odd_count() -> None:
    weighted = [
        make_exposure("A", "Technology", 100.0, pe=10.0),
        make_exposure("B", "Technology", 100.0, pe=20.0),
        make_exposure("C", "Technology", 100.0, pe=30.0),
    ]
    ctx = _by_etf_ctx(weighted)

    assert compute(ctx)["valuation"]["pe_distribution"]["median_pe"] == pytest.approx(20.0)


def test_compute_median_pe_with_even_count_averages_the_two_middle_values() -> None:
    weighted = [
        make_exposure("A", "Technology", 100.0, pe=10.0),
        make_exposure("B", "Technology", 100.0, pe=20.0),
        make_exposure("C", "Technology", 100.0, pe=30.0),
        make_exposure("D", "Technology", 100.0, pe=40.0),
    ]
    ctx = _by_etf_ctx(weighted)

    assert compute(ctx)["valuation"]["pe_distribution"]["median_pe"] == pytest.approx(25.0)


def test_compute_median_pe_is_none_when_no_company_has_pe() -> None:
    weighted = [make_exposure("A", "Technology", 100.0, pe=None)]
    ctx = _by_etf_ctx(weighted)

    assert compute(ctx)["valuation"]["pe_distribution"]["median_pe"] is None


# --- pe_extremes ---------------------------------------------------------


def test_compute_pe_extremes_orders_cheapest_ascending_and_most_expensive_descending() -> None:
    weighted = [
        make_exposure("MID", "Technology", 100.0, pe=20.0),
        make_exposure("CHEAP", "Energy", 100.0, pe=5.0),
        make_exposure("PRICEY", "Technology", 100.0, pe=50.0),
    ]
    ctx = _by_etf_ctx(weighted)

    extremes = compute(ctx)["valuation"]["pe_extremes"]

    assert [e["symbol"] for e in extremes["cheapest"]] == ["CHEAP", "MID", "PRICEY"]
    assert [e["symbol"] for e in extremes["most_expensive"]] == ["PRICEY", "MID", "CHEAP"]


def test_compute_pe_extremes_excludes_companies_without_pe() -> None:
    weighted = [
        make_exposure("HASPE", "Technology", 100.0, pe=20.0),
        make_exposure("NOPE", "Technology", 100.0, pe=None),
    ]
    ctx = _by_etf_ctx(weighted)

    extremes = compute(ctx)["valuation"]["pe_extremes"]

    assert [e["symbol"] for e in extremes["cheapest"]] == ["HASPE"]
    assert [e["symbol"] for e in extremes["most_expensive"]] == ["HASPE"]


def test_compute_pe_extremes_caps_at_top_n_five() -> None:
    weighted = [make_exposure(f"SYM{i}", "Technology", 100.0, pe=float(i)) for i in range(8)]
    ctx = _by_etf_ctx(weighted)

    extremes = compute(ctx)["valuation"]["pe_extremes"]

    assert len(extremes["cheapest"]) == 5
    assert len(extremes["most_expensive"]) == 5
    assert [e["symbol"] for e in extremes["cheapest"]] == ["SYM0", "SYM1", "SYM2", "SYM3", "SYM4"]
    assert [e["symbol"] for e in extremes["most_expensive"]] == ["SYM7", "SYM6", "SYM5", "SYM4", "SYM3"]


def test_compute_pe_extremes_entry_carries_exposure_and_pct_of_portfolio() -> None:
    weighted = [make_exposure("ONLY", "Technology", 250.0, pe=20.0)]
    ctx = make_context({"A": 1000.0}, {"A": make_raw(10.0, 20.0, 30.0, 40.0)}, weighted)

    entry = compute(ctx)["valuation"]["pe_extremes"]["cheapest"][0]

    assert entry == {
        "symbol": "ONLY",
        "sector": "Technology",
        "pe": 20.0,
        "total_exposure": 250.0,
        "pct_of_portfolio": 25.0,
    }
