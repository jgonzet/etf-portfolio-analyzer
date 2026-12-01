import json
import logging
from pathlib import Path
from typing import NoReturn

import pytest

import app.services.market_data as market_data
from app.services import market_data_provider as provider
from app.services.cache import JsonFileCache
from app.types import DataIssue, RawHolding

# --- cache orchestration: get_etf_holdings / get_company_profile -------
#
# These exercise the cache wrapper in market_data.py against a mocked
# market_data_provider. JsonFileCache itself is covered in tests/test_cache.py.

HOLDINGS_VOO: list[RawHolding] = [
    {"Symbol": "NVDA", "Name": "NVIDIA Corp", "holding_percent": 0.30, "etf_price": 400.0},
    {"Symbol": "MSFT", "Name": "Microsoft Corp", "holding_percent": 0.20, "etf_price": 400.0},
]


_OTHER_CACHE_FILES = {
    "_asset_classes_cache": "asset_classes.json",
    "_equity_holdings_cache": "equity_holdings.json",
}


def _raise_value_error(*args: object, **kwargs: object) -> NoReturn:
    raise ValueError("yfinance unavailable")


@pytest.fixture
def isolated_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point the module cache singletons at tmp_path and force CACHE_ENABLED on."""
    monkeypatch.setattr(
        market_data,
        "_holdings_cache",
        JsonFileCache(tmp_path / "etf_holdings.json", market_data.CACHE_TTL_SECONDS),
    )
    monkeypatch.setattr(
        market_data,
        "_company_profile_cache",
        JsonFileCache(tmp_path / "company_profiles.json", market_data.CACHE_TTL_SECONDS),
    )
    for attr, filename in _OTHER_CACHE_FILES.items():
        monkeypatch.setattr(
            market_data,
            attr,
            JsonFileCache(tmp_path / filename, market_data.CACHE_TTL_SECONDS),
        )
    monkeypatch.setattr(market_data, "CACHE_ENABLED", True)
    return tmp_path


def test_get_etf_holdings_cache_hit_does_not_refetch(
    isolated_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []

    def fake_fetch(ticker: str) -> list[RawHolding]:
        calls.append(ticker)
        return HOLDINGS_VOO

    monkeypatch.setattr(provider, "fetch_etf_holdings", fake_fetch)

    first = market_data.get_etf_holdings("VOO", [])
    second = market_data.get_etf_holdings("VOO", [])

    assert first == second == HOLDINGS_VOO
    assert calls == ["VOO"]


def test_get_etf_holdings_persists_entry_to_cache_file(
    isolated_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(provider, "fetch_etf_holdings", lambda ticker: HOLDINGS_VOO)

    market_data.get_etf_holdings("VOO", [])

    stored = json.loads((isolated_cache / "etf_holdings.json").read_text(encoding="utf-8"))
    assert set(stored) == {"VOO"}
    assert stored["VOO"]["value"] == HOLDINGS_VOO
    assert isinstance(stored["VOO"]["ts"], float)


def test_get_etf_holdings_serves_stale_and_warns_when_refetch_fails(
    isolated_cache: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    monkeypatch.setattr("app.services.cache.time.time", lambda: 1_000.0)
    monkeypatch.setattr(provider, "fetch_etf_holdings", lambda ticker: HOLDINGS_VOO)
    market_data.get_etf_holdings("VOO", [])

    monkeypatch.setattr(
        "app.services.cache.time.time",
        lambda: 1_000.0 + market_data.CACHE_TTL_SECONDS + 1.0,
    )
    monkeypatch.setattr(provider, "fetch_etf_holdings", _raise_value_error)

    with caplog.at_level(logging.WARNING, logger="app.services.market_data"):
        result = market_data.get_etf_holdings("VOO", [])

    assert result == HOLDINGS_VOO
    assert "stale" in caplog.text.lower()
    assert any(r.levelno == logging.WARNING for r in caplog.records)


def test_get_etf_holdings_reports_stale_cache_with_its_age_in_days(
    isolated_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.services.cache.time.time", lambda: 1_000.0)
    monkeypatch.setattr(provider, "fetch_etf_holdings", lambda ticker: HOLDINGS_VOO)
    market_data.get_etf_holdings("VOO", [])

    monkeypatch.setattr(
        "app.services.cache.time.time",
        lambda: 1_000.0 + 5 * 86400 + 60.0,
    )
    monkeypatch.setattr(provider, "fetch_etf_holdings", _raise_value_error)
    issues: list[DataIssue] = []

    market_data.get_etf_holdings("VOO", issues)

    assert issues == [{"code": "stale_cache", "etf": "VOO", "dataset": "holdings", "age_days": 5}]


def test_get_etf_holdings_reports_nothing_on_a_fresh_cache_hit(
    isolated_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(provider, "fetch_etf_holdings", lambda ticker: HOLDINGS_VOO)
    market_data.get_etf_holdings("VOO", [])
    issues: list[DataIssue] = []

    market_data.get_etf_holdings("VOO", issues)

    assert issues == []


def test_get_etf_holdings_reraises_when_nothing_cached_and_fetch_fails(
    isolated_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(provider, "fetch_etf_holdings", _raise_value_error)

    with pytest.raises(ValueError):
        market_data.get_etf_holdings("QQQ", [])


def test_cache_disabled_refetches_even_with_a_cache_file(
    isolated_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stale_value: list[RawHolding] = [
        {"Symbol": "OLD", "Name": "Old Corp", "holding_percent": 0.1, "etf_price": 1.0}
    ]
    market_data._holdings_cache.set("VOO", stale_value)
    monkeypatch.setattr(market_data, "CACHE_ENABLED", False)

    calls: list[str] = []

    def fake_fetch(ticker: str) -> list[RawHolding]:
        calls.append(ticker)
        return HOLDINGS_VOO

    monkeypatch.setattr(provider, "fetch_etf_holdings", fake_fetch)

    assert market_data.get_etf_holdings("VOO", []) == HOLDINGS_VOO
    assert market_data.get_etf_holdings("VOO", []) == HOLDINGS_VOO
    assert calls == ["VOO", "VOO"]
    # the cache file is neither read nor written while disabled
    assert market_data._holdings_cache.get_stale("VOO") == stale_value


def test_get_company_profile_cache_hit_does_not_refetch(
    isolated_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []

    def fake_fetch(symbol: str) -> dict:
        calls.append(symbol)
        return {"sector": "Technology", "pe": 45.2}

    monkeypatch.setattr(provider, "fetch_company_profile", fake_fetch)

    assert market_data.get_company_profile("NVDA", "VOO", []) == {"sector": "Technology", "pe": 45.2}
    assert market_data.get_company_profile("NVDA", "VOO", []) == {"sector": "Technology", "pe": 45.2}
    assert calls == ["NVDA"]


def test_get_company_profile_returns_unavailable_and_none_pe_when_fetch_fails_and_no_stale(
    isolated_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(provider, "fetch_company_profile", _raise_value_error)

    assert market_data.get_company_profile("NVDA", "VOO", []) == {"sector": "Unavailable", "pe": None}


def test_get_company_profile_serves_stale_when_fetch_fails(
    isolated_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.services.cache.time.time", lambda: 1_000.0)
    monkeypatch.setattr(provider, "fetch_company_profile", lambda symbol: {"sector": "Technology", "pe": 45.2})
    market_data.get_company_profile("NVDA", "VOO", [])

    monkeypatch.setattr(
        "app.services.cache.time.time",
        lambda: 1_000.0 + market_data.CACHE_TTL_SECONDS + 1.0,
    )
    monkeypatch.setattr(provider, "fetch_company_profile", _raise_value_error)

    assert market_data.get_company_profile("NVDA", "VOO", []) == {"sector": "Technology", "pe": 45.2}

def test_get_company_profile_reports_stale_cache_for_the_etf_whose_holding_it_is(
    isolated_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.services.cache.time.time", lambda: 1_000.0)
    monkeypatch.setattr(provider, "fetch_company_profile", lambda symbol: {"sector": "Technology", "pe": 45.2})
    market_data.get_company_profile("NVDA", "VOO", [])

    monkeypatch.setattr(
        "app.services.cache.time.time",
        lambda: 1_000.0 + market_data.CACHE_TTL_SECONDS + 1.0,
    )
    monkeypatch.setattr(provider, "fetch_company_profile", _raise_value_error)
    issues: list[DataIssue] = []

    market_data.get_company_profile("NVDA", "VOO", issues)

    assert issues == [{"code": "stale_cache", "etf": "VOO", "dataset": "company_profiles", "age_days": 3}]


def test_get_company_profile_reports_dataset_omitted_when_it_falls_back_to_unavailable(
    isolated_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(provider, "fetch_company_profile", _raise_value_error)
    issues: list[DataIssue] = []

    market_data.get_company_profile("NVDA", "VOO", issues)

    assert issues == [{"code": "dataset_omitted", "etf": "VOO", "dataset": "company_profiles"}]


def test_get_company_profile_does_not_cache_the_unavailable_fallback(
    isolated_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(provider, "fetch_company_profile", _raise_value_error)
    market_data.get_company_profile("NVDA", "VOO", [])

    monkeypatch.setattr(provider, "fetch_company_profile", lambda symbol: {"sector": "Technology", "pe": 45.2})

    assert market_data.get_company_profile("NVDA", "VOO", []) == {"sector": "Technology", "pe": 45.2}


def test_get_company_profile_caches_a_provider_answer_without_sector(
    isolated_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []

    def fetch(symbol: str) -> dict:
        calls.append(symbol)
        return {"sector": "Unknown", "pe": None}

    monkeypatch.setattr(provider, "fetch_company_profile", fetch)
    issues: list[DataIssue] = []

    market_data.get_company_profile("005930.KQ", "EWY", issues)
    market_data.get_company_profile("005930.KQ", "EWY", issues)

    assert calls == ["005930.KQ"]
    assert issues == []


# --- the four getters that share _cached_fetch ---------------------------
#
# (getter name, provider function name, cache file, value it returns)
_SHARED_GETTERS = [
    ("get_etf_holdings", "fetch_etf_holdings", "etf_holdings.json", [{"Symbol": "NVDA"}]),
    ("get_asset_classes", "fetch_asset_classes", "asset_classes.json", {"stockPosition": 0.9}),
    ("get_equity_holdings", "fetch_equity_holdings", "equity_holdings.json", {"pe": 25.0}),
]
_SHARED_IDS = [g[0] for g in _SHARED_GETTERS]


@pytest.mark.parametrize("getter,fetcher,filename,value", _SHARED_GETTERS, ids=_SHARED_IDS)
def test_shared_getter_miss_fetches_once_then_hits_cache(
    isolated_cache: Path,
    monkeypatch: pytest.MonkeyPatch,
    getter: str,
    fetcher: str,
    filename: str,
    value: object,
) -> None:
    calls: list[str] = []

    def fake_fetch(ticker: str) -> object:
        calls.append(ticker)
        return value

    monkeypatch.setattr(provider, fetcher, fake_fetch)
    get = getattr(market_data, getter)

    assert get("VOO", []) == value
    assert get("VOO", []) == value
    assert calls == ["VOO"]
    stored = json.loads((isolated_cache / filename).read_text(encoding="utf-8"))
    assert stored["VOO"]["value"] == value


@pytest.mark.parametrize("getter,fetcher,filename,value", _SHARED_GETTERS, ids=_SHARED_IDS)
def test_shared_getter_writes_only_its_own_cache_file(
    isolated_cache: Path,
    monkeypatch: pytest.MonkeyPatch,
    getter: str,
    fetcher: str,
    filename: str,
    value: object,
) -> None:
    monkeypatch.setattr(provider, fetcher, lambda ticker: value)

    getattr(market_data, getter)("VOO", [])

    assert [p.name for p in isolated_cache.iterdir()] == [filename]


def test_shared_getters_do_not_mix_values_for_the_same_ticker(
    isolated_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for _, fetcher, _, value in _SHARED_GETTERS:
        monkeypatch.setattr(provider, fetcher, lambda ticker, v=value: v)

    for getter, _, _, _ in _SHARED_GETTERS:
        getattr(market_data, getter)("VOO", [])
    # drop the provider: every answer below must come from its own cache
    for _, fetcher, _, _ in _SHARED_GETTERS:
        monkeypatch.setattr(provider, fetcher, _raise_value_error)

    for getter, _, _, value in _SHARED_GETTERS:
        assert getattr(market_data, getter)("VOO", []) == value


@pytest.mark.parametrize("getter,fetcher,filename,value", _SHARED_GETTERS, ids=_SHARED_IDS)
def test_shared_getter_serves_stale_copy_with_warning_when_refetch_fails(
    isolated_cache: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    getter: str,
    fetcher: str,
    filename: str,
    value: object,
) -> None:
    monkeypatch.setattr("app.services.cache.time.time", lambda: 1_000.0)
    monkeypatch.setattr(provider, fetcher, lambda ticker: value)
    get = getattr(market_data, getter)
    get("VOO", [])  # stored at t=1000

    monkeypatch.setattr(
        "app.services.cache.time.time",
        lambda: 1_000.0 + market_data.CACHE_TTL_SECONDS + 1,
    )
    monkeypatch.setattr(provider, fetcher, _raise_value_error)

    with caplog.at_level(logging.WARNING):
        assert get("VOO", []) == value

    assert "stale" in caplog.text.lower()
    assert "VOO" in caplog.text


@pytest.mark.parametrize("getter,fetcher,filename,value", _SHARED_GETTERS, ids=_SHARED_IDS)
def test_shared_getter_reraises_when_nothing_cached_and_fetch_fails(
    isolated_cache: Path,
    monkeypatch: pytest.MonkeyPatch,
    getter: str,
    fetcher: str,
    filename: str,
    value: object,
) -> None:
    monkeypatch.setattr(provider, fetcher, _raise_value_error)

    with pytest.raises(ValueError):
        getattr(market_data, getter)("QQQ", [])


@pytest.mark.parametrize("getter,fetcher,filename,value", _SHARED_GETTERS, ids=_SHARED_IDS)
def test_shared_getter_cache_disabled_never_touches_cache_files(
    isolated_cache: Path,
    monkeypatch: pytest.MonkeyPatch,
    getter: str,
    fetcher: str,
    filename: str,
    value: object,
) -> None:
    monkeypatch.setattr(market_data, "CACHE_ENABLED", False)
    calls: list[str] = []

    def fake_fetch(ticker: str) -> object:
        calls.append(ticker)
        return value

    monkeypatch.setattr(provider, fetcher, fake_fetch)
    get = getattr(market_data, getter)

    assert get("VOO", []) == value
    assert get("VOO", []) == value
    assert calls == ["VOO", "VOO"]
    assert list(isolated_cache.iterdir()) == []


class _UnwritableCache(JsonFileCache):
    """A cache whose every write fails, as with a full disk."""

    def set(self, key: str, value: object) -> None:
        raise OSError("No space left on device")


@pytest.mark.parametrize("getter,fetcher,filename,value", _SHARED_GETTERS, ids=_SHARED_IDS)
def test_shared_getter_returns_the_fetched_value_when_caching_it_fails(
    isolated_cache: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    getter: str,
    fetcher: str,
    filename: str,
    value: object,
) -> None:
    cache_attr = {"get_etf_holdings": "_holdings_cache", "get_asset_classes": "_asset_classes_cache",
                  "get_equity_holdings": "_equity_holdings_cache"}[getter]
    monkeypatch.setattr(market_data, cache_attr, _UnwritableCache(isolated_cache / filename, 60))
    monkeypatch.setattr(provider, fetcher, lambda ticker: value)
    issues: list[DataIssue] = []

    with caplog.at_level(logging.WARNING):
        assert getattr(market_data, getter)("VOO", issues) == value

    assert issues == []
    assert "Could not cache VOO" in caplog.text


def test_get_company_profile_returns_the_fetched_profile_when_caching_it_fails(
    isolated_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        market_data, "_company_profile_cache", _UnwritableCache(isolated_cache / "company_profiles.json", 60)
    )
    monkeypatch.setattr(provider, "fetch_company_profile", lambda symbol: {"sector": "Technology", "pe": 30.0})

    assert market_data.get_company_profile("NVDA", "VOO", []) == {"sector": "Technology", "pe": 30.0}
