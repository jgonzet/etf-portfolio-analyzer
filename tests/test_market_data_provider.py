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
