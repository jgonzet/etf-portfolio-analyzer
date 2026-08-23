import pytest

import app.services.market_data as market_data
from app.services.market_data import get_all_holdings, group_by_sector, weight_by_exposure
from app.types import ExposureBySymbol, Holding, Position, RawHolding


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


# --- get_all_holdings --------------------------------------------------

RAW_HOLDINGS_BY_ETF: dict[str, list[RawHolding]] = {
    "VOO": [
        {"Symbol": "NVDA", "Name": "NVIDIA Corp", "holding_percent": 0.30, "etf_price": 400.0},
        {"Symbol": "MSFT", "Name": "Microsoft Corp", "holding_percent": 0.20, "etf_price": 400.0},
    ],
    "QQQ": [
        {"Symbol": "NVDA", "Name": "NVIDIA Corp", "holding_percent": 0.25, "etf_price": 300.0},
        {"Symbol": "AAPL", "Name": "Apple Inc", "holding_percent": 0.15, "etf_price": 300.0},
    ],
}

SECTOR_BY_SYMBOL = {
    "NVDA": "Technology",
    "MSFT": "Technology",
    "AAPL": "Technology",
}


def _fake_get_etf_holdings(ticker: str) -> list[RawHolding]:
    if ticker == "BAD":
        raise ValueError("no se pudo obtener holdings")
    return RAW_HOLDINGS_BY_ETF[ticker]


def _fake_get_sector(symbol: str) -> str:
    return SECTOR_BY_SYMBOL[symbol]


@pytest.fixture
def mock_market_data(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(market_data, "get_etf_holdings", _fake_get_etf_holdings)
    monkeypatch.setattr(market_data, "get_sector", _fake_get_sector)


def test_get_all_holdings_adds_sector_etf_and_quantity(mock_market_data: None) -> None:
    portfolio: list[Position] = [
        {"ticker": "VOO", "quantity": 10},
        {"ticker": "QQQ", "quantity": 20},
    ]

    holdings = get_all_holdings(portfolio)

    assert len(holdings) == 4
    nvda_from_voo = next(h for h in holdings if h["Symbol"] == "NVDA" and h["etf"] == "VOO")
    assert nvda_from_voo["sector"] == "Technology"
    assert nvda_from_voo["quantity"] == 10
    assert nvda_from_voo["holding_percent"] == 0.30


def test_get_all_holdings_skips_etf_that_raises(mock_market_data: None) -> None:
    portfolio: list[Position] = [
        {"ticker": "VOO", "quantity": 10},
        {"ticker": "BAD", "quantity": 5},
    ]

    holdings = get_all_holdings(portfolio)

    assert {h["etf"] for h in holdings} == {"VOO"}
    assert len(holdings) == 2


# --- weight_by_exposure --------------------------------------------------


@pytest.fixture
def holdings_two_etfs_with_overlap() -> list[Holding]:
    return [
        make_holding("NVDA", "NVIDIA Corp", 0.30, 400.0, "VOO", 10, "Technology"),
        make_holding("MSFT", "Microsoft Corp", 0.20, 400.0, "VOO", 10, "Technology"),
        make_holding("NVDA", "NVIDIA Corp", 0.25, 300.0, "QQQ", 20, "Technology"),
        make_holding("AAPL", "Apple Inc", 0.15, 300.0, "QQQ", 20, "Technology"),
    ]


def test_weight_by_exposure_computes_dollar_exposure_per_symbol(
    holdings_two_etfs_with_overlap: list[Holding],
) -> None:
    result = {e["symbol"]: e for e in weight_by_exposure(holdings_two_etfs_with_overlap)}

    assert result["NVDA"]["exposure_by_etf"] == pytest.approx({"VOO": 1200.0, "QQQ": 1500.0})
    assert result["MSFT"]["exposure_by_etf"] == pytest.approx({"VOO": 800.0})
    assert result["AAPL"]["exposure_by_etf"] == pytest.approx({"QQQ": 900.0})


def test_weight_by_exposure_single_etf_holding_has_one_entry(
    holdings_two_etfs_with_overlap: list[Holding],
) -> None:
    result = {e["symbol"]: e for e in weight_by_exposure(holdings_two_etfs_with_overlap)}

    assert len(result["MSFT"]["exposure_by_etf"]) == 1


def test_weight_by_exposure_overlap_sums_total_exposure_across_etfs(
    holdings_two_etfs_with_overlap: list[Holding],
) -> None:
    result = {e["symbol"]: e for e in weight_by_exposure(holdings_two_etfs_with_overlap)}

    nvda = result["NVDA"]
    assert nvda["total_exposure"] == pytest.approx(1200.0 + 1500.0)
    assert set(nvda["exposure_by_etf"]) == {"VOO", "QQQ"}


# --- group_by_sector --------------------------------------------------


@pytest.fixture
def weighted_two_sectors() -> list[ExposureBySymbol]:
    return [
        make_exposure("NVDA", "Technology", 600.0, {"VOO": 400.0, "QQQ": 200.0}),
        make_exposure("MSFT", "Technology", 150.0, {"VOO": 150.0}),
        make_exposure("JPM", "Financial Services", 250.0, {"SPY": 250.0}),
    ]


def test_group_by_sector_aggregates_symbols_in_same_sector(
    weighted_two_sectors: list[ExposureBySymbol],
) -> None:
    result = {s["sector"]: s for s in group_by_sector(weighted_two_sectors)}

    tech = result["Technology"]
    assert tech["total_exposure"] == pytest.approx(750.0)
    assert tech["exposure_by_etf"] == pytest.approx({"VOO": 550.0, "QQQ": 200.0})


def test_group_by_sector_percent_adds_up_to_100(
    weighted_two_sectors: list[ExposureBySymbol],
) -> None:
    result = group_by_sector(weighted_two_sectors)

    assert sum(s["percent"] for s in result) == pytest.approx(100.0)
