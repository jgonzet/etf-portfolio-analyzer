from types import SimpleNamespace
from typing import Any

import pandas as pd
import pytest

from app.services import market_data_provider as provider

# `fetch_etf_holdings` against a fake `yf.Ticker`, so no network is involved.

TOP_HOLDINGS = pd.DataFrame(
    {"Symbol": ["NVDA"], "Name": ["NVIDIA Corp"], "Holding Percent": [0.5]}
).set_index("Symbol")


class Http404(Exception):
    response = SimpleNamespace(status_code=404)


def fake_ticker(info: Any, top_holdings: Any) -> Any:
    """A ticker whose `.info` / `.funds_data.top_holdings` return or raise the given values."""

    class FakeTicker:
        @property
        def info(self) -> Any:
            if isinstance(info, Exception):
                raise info
            return info

        @property
        def funds_data(self) -> Any:
            if isinstance(top_holdings, Exception):
                raise top_holdings
            return SimpleNamespace(top_holdings=top_holdings)

    return FakeTicker()


def use(monkeypatch: pytest.MonkeyPatch, ticker: Any) -> None:
    monkeypatch.setattr(provider.yf, "Ticker", lambda symbol: ticker)


def test_fetch_etf_holdings_attaches_the_price_to_each_holding(monkeypatch: pytest.MonkeyPatch) -> None:
    use(monkeypatch, fake_ticker({"regularMarketPrice": 10.0}, TOP_HOLDINGS))

    holdings = provider.fetch_etf_holdings("VOO")

    assert [h["etf_price"] for h in holdings] == [10.0]


def test_fetch_etf_holdings_raises_a_fetch_error_when_there_is_no_price(monkeypatch: pytest.MonkeyPatch) -> None:
    use(monkeypatch, fake_ticker({}, TOP_HOLDINGS))

    with pytest.raises(provider.ETFFetchError, match="No price available"):
        provider.fetch_etf_holdings("VOO")


def test_fetch_etf_holdings_reports_a_nonexistent_ticker_as_not_found_even_without_a_price(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # `.info` comes back near-empty for a ticker that doesn't exist; the 404 from
    # `funds_data` must win over the missing price.
    use(monkeypatch, fake_ticker({}, Http404()))

    with pytest.raises(provider.ETFNotFoundError):
        provider.fetch_etf_holdings("NOPE")


def test_fetch_etf_holdings_classifies_a_failing_info_lookup_instead_of_leaking_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    use(monkeypatch, fake_ticker(TimeoutError("slow"), TOP_HOLDINGS))

    with pytest.raises(provider.ETFFetchError):
        provider.fetch_etf_holdings("VOO")


# `fetch_equity_holdings` / `fetch_asset_classes`: a value Yahoo sends that is not
# a usable number must raise, so the ETF is left out instead of turning a
# portfolio-wide weighted figure into NaN.


def fund_ticker(equity_holdings: Any = None, asset_classes: Any = None) -> Any:
    """A ticker whose `.funds_data` returns the given equity holdings and asset classes."""
    return SimpleNamespace(funds_data=SimpleNamespace(equity_holdings=equity_holdings, asset_classes=asset_classes))


def pe_frame(earnings_yield: Any) -> pd.DataFrame:
    return pd.DataFrame({"VOO": [earnings_yield]}, index=["Price/Earnings"])


def test_fetch_equity_holdings_inverts_the_earnings_yield(monkeypatch: pytest.MonkeyPatch) -> None:
    use(monkeypatch, fund_ticker(equity_holdings=pe_frame(0.05)))

    assert provider.fetch_equity_holdings("VOO") == {"pe": pytest.approx(20.0)}


@pytest.mark.parametrize(
    "earnings_yield", [float("nan"), float("inf"), 0.0, -0.02, "n/a"], ids=["nan", "inf", "zero", "negative", "text"]
)
def test_fetch_equity_holdings_raises_on_an_unusable_yield(monkeypatch: pytest.MonkeyPatch, earnings_yield: Any) -> None:
    use(monkeypatch, fund_ticker(equity_holdings=pe_frame(earnings_yield)))

    with pytest.raises(provider.ETFFetchError):
        provider.fetch_equity_holdings("VOO")


def test_fetch_equity_holdings_raises_when_the_pe_row_is_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    use(monkeypatch, fund_ticker(equity_holdings=pd.DataFrame({"VOO": [1.0]}, index=["Price/Book"])))

    with pytest.raises(provider.ETFFetchError, match="No P/E"):
        provider.fetch_equity_holdings("VOO")


def test_fetch_asset_classes_treats_a_missing_category_as_zero(monkeypatch: pytest.MonkeyPatch) -> None:
    use(monkeypatch, fund_ticker(asset_classes={"stockPosition": 0.9, "cashPosition": 0.1}))

    assert provider.fetch_asset_classes("VOO") == {
        "stock_pct": pytest.approx(90.0),
        "bond_pct": 0.0,
        "cash_pct": pytest.approx(10.0),
        "preferred_pct": 0.0,
    }


@pytest.mark.parametrize("value", [float("nan"), None], ids=["nan", "none"])
def test_fetch_asset_classes_raises_on_an_unusable_value(monkeypatch: pytest.MonkeyPatch, value: Any) -> None:
    use(monkeypatch, fund_ticker(asset_classes={"stockPosition": 0.9, "bondPosition": value}))

    with pytest.raises(provider.ETFFetchError, match="bondPosition"):
        provider.fetch_asset_classes("VOO")


def test_fetch_etf_holdings_falls_back_to_previous_close_when_the_price_is_nan(monkeypatch: pytest.MonkeyPatch) -> None:
    use(monkeypatch, fake_ticker({"regularMarketPrice": float("nan"), "previousClose": 9.5}, TOP_HOLDINGS))

    assert [h["etf_price"] for h in provider.fetch_etf_holdings("VOO")] == [9.5]
