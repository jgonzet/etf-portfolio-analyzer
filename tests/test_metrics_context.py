import pytest

import app.metrics.context as context
from app.metrics.context import _etf_usd_exposure, build_context
from app.types import ExcludedETF, ExposureBySymbol, Holding, Position


def make_holding(
    symbol: str,
    name: str,
    holding_percent: float,
    etf_price: float,
    etf: str,
    quantity: float,
    sector: str,
) -> Holding:
    return {
        "Symbol": symbol,
        "Name": name,
        "holding_percent": holding_percent,
        "etf_price": etf_price,
        "sector": sector,
        "etf": etf,
        "quantity": quantity,
    }


# --- _etf_usd_exposure --------------------------------------------------


def test_etf_usd_exposure_is_quantity_times_price_not_exposure_by_etf() -> None:
    portfolio: list[Position] = [{"ticker": "VOO", "quantity": 10}]
    # holding_percent-weighted exposure would be 400.0 * 0.05 * 10 = 200.0,
    # very different from quantity * price = 4000.0 — proves the function
    # doesn't derive its result from holding_percent/exposure_by_etf.
    holdings = [make_holding("NVDA", "NVIDIA Corp", 0.05, 400.0, "VOO", 10, "Technology")]

    result = _etf_usd_exposure(portfolio, holdings)

    assert result == {"VOO": 4000.0}


def test_etf_usd_exposure_empty_portfolio_returns_empty_dict() -> None:
    assert _etf_usd_exposure([], []) == {}


def test_etf_usd_exposure_etf_with_empty_holdings_list_is_silently_absent() -> None:
    # Fetch succeeded but returned no holdings at all (documented gap in
    # docs/PROGRESS.md): the ETF has no `holding` row to source `etf_price`
    # from, so it's dropped from the result instead of appearing as 0.0.
    portfolio: list[Position] = [{"ticker": "VOO", "quantity": 10}]

    result = _etf_usd_exposure(portfolio, [])

    assert result == {}


def test_etf_usd_exposure_sums_quantity_across_duplicate_ticker_positions() -> None:
    portfolio: list[Position] = [
        {"ticker": "VOO", "quantity": 10},
        {"ticker": "VOO", "quantity": 5},
    ]
    holdings = [make_holding("NVDA", "NVIDIA Corp", 0.30, 400.0, "VOO", 10, "Technology")]

    result = _etf_usd_exposure(portfolio, holdings)

    assert result == {"VOO": pytest.approx(15 * 400.0)}


# --- build_context --------------------------------------------------


@pytest.fixture
def mock_holdings_pipeline(monkeypatch: pytest.MonkeyPatch) -> tuple[list[Holding], list[ExcludedETF]]:
    holdings = [
        make_holding("NVDA", "NVIDIA Corp", 0.30, 400.0, "VOO", 10, "Technology"),
        make_holding("MSFT", "Microsoft Corp", 0.20, 400.0, "VOO", 10, "Technology"),
    ]
    excluded: list[ExcludedETF] = [{"ticker": "BAD", "reason": "fetch_error", "detail": "boom"}]
    weighted: list[ExposureBySymbol] = [
        {
            "symbol": "NVDA",
            "name": "NVIDIA Corp",
            "sector": "Technology",
            "total_exposure": 1200.0,
            "exposure_by_etf": {"VOO": 1200.0},
        }
    ]

    monkeypatch.setattr(context, "get_all_holdings", lambda portfolio: (holdings, excluded))
    monkeypatch.setattr(context, "weight_by_exposure", lambda h: weighted)

    return holdings, excluded


def test_build_context_total_usd_exposure_matches_sum_of_etf_usd_exposure(
    mock_holdings_pipeline: tuple[list[Holding], list[ExcludedETF]],
) -> None:
    portfolio: list[Position] = [{"ticker": "VOO", "quantity": 10}, {"ticker": "BAD", "quantity": 5}]

    ctx = build_context(portfolio)

    assert ctx["total_usd_exposure"] == pytest.approx(sum(ctx["etf_usd_exposure"].values()))


def test_build_context_assembles_all_fields_from_the_pipeline(
    mock_holdings_pipeline: tuple[list[Holding], list[ExcludedETF]],
) -> None:
    holdings, excluded = mock_holdings_pipeline
    portfolio: list[Position] = [{"ticker": "VOO", "quantity": 10}, {"ticker": "BAD", "quantity": 5}]

    ctx = build_context(portfolio)

    assert ctx["portfolio"] == portfolio
    assert ctx["holdings"] == holdings
    assert ctx["excluded"] == excluded
    assert ctx["etf_usd_exposure"] == {"VOO": pytest.approx(4000.0)}
