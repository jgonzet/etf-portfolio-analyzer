from pathlib import Path
from typing import NoReturn

import pytest

import app.metrics.context as context
import app.services.market_data as market_data
from app.metrics.context import (
    _build_holdings,
    _etf_usd_exposure,
    _fetch_by_etf,
    _unique_issues,
    _weight_by_exposure,
    build_context,
)
from app.services import market_data_provider as provider
from app.services.cache import JsonFileCache
from app.types import AssetClassRaw, DataIssue, ExposureBySymbol, Holding, Position, RawHolding


def make_holding(
    symbol: str,
    name: str,
    holding_percent: float,
    etf_price: float,
    etf: str,
    quantity: float,
    sector: str,
    pe: float | None = None,
) -> Holding:
    return {
        "Symbol": symbol,
        "Name": name,
        "holding_percent": holding_percent,
        "etf_price": etf_price,
        "sector": sector,
        "pe": pe,
        "etf": etf,
        "quantity": quantity,
    }


def _raise_value_error(*args: object, **kwargs: object) -> NoReturn:
    raise ValueError("yfinance unavailable")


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


# --- _build_holdings --------------------------------------------------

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


def _fake_get_etf_holdings(ticker: str, issues: list[DataIssue]) -> list[RawHolding]:
    if ticker == "BAD":
        raise ValueError("no se pudo obtener holdings")
    return RAW_HOLDINGS_BY_ETF[ticker]


PE_BY_SYMBOL = {"NVDA": 45.2, "MSFT": 30.1, "AAPL": None}


def _fake_get_company_profile(symbol: str, etf: str, issues: list[DataIssue]) -> dict:
    return {"sector": SECTOR_BY_SYMBOL[symbol], "pe": PE_BY_SYMBOL[symbol]}


@pytest.fixture
def mock_context_fetch(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(context, "get_etf_holdings", _fake_get_etf_holdings)
    monkeypatch.setattr(context, "get_company_profile", _fake_get_company_profile)


def test_build_holdings_adds_sector_etf_and_quantity(mock_context_fetch: None) -> None:
    portfolio: list[Position] = [
        {"ticker": "VOO", "quantity": 10},
        {"ticker": "QQQ", "quantity": 20},
    ]

    issues: list[DataIssue] = []
    holdings = _build_holdings(portfolio, issues)

    assert len(holdings) == 4
    assert issues == []
    nvda_from_voo = next(h for h in holdings if h["Symbol"] == "NVDA" and h["etf"] == "VOO")
    assert nvda_from_voo["sector"] == "Technology"
    assert nvda_from_voo["pe"] == 45.2
    assert nvda_from_voo["quantity"] == 10
    assert nvda_from_voo["holding_percent"] == 0.30


def test_build_holdings_carries_none_pe_when_company_has_no_meaningful_pe(
    mock_context_fetch: None,
) -> None:
    holdings = _build_holdings([{"ticker": "QQQ", "quantity": 20}], [])

    aapl = next(h for h in holdings if h["Symbol"] == "AAPL")
    assert aapl["pe"] is None


def test_build_holdings_skips_etf_that_raises(mock_context_fetch: None) -> None:
    portfolio: list[Position] = [
        {"ticker": "VOO", "quantity": 10},
        {"ticker": "BAD", "quantity": 5},
    ]

    issues: list[DataIssue] = []
    holdings = _build_holdings(portfolio, issues)

    assert {h["etf"] for h in holdings} == {"VOO"}
    assert len(holdings) == 2
    assert issues == [{"code": "etf_excluded", "etf": "BAD", "reason": "fetch_error"}]


def test_build_holdings_excludes_an_etf_that_returns_no_holdings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(context, "get_etf_holdings", lambda ticker, issues: [])
    issues: list[DataIssue] = []

    holdings = _build_holdings([{"ticker": "VOO", "quantity": 1}], issues)

    assert holdings == []
    assert issues == [{"code": "etf_excluded", "etf": "VOO", "reason": "no_holdings"}]


@pytest.fixture
def isolated_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point the module cache singletons at tmp_path and force CACHE_ENABLED on.

    `context.get_etf_holdings`/`context.get_company_profile` are the same
    function objects as `market_data`'s (imported, not reimplemented), so
    patching the cache singletons here exercises the real cache chain
    through `context`.
    """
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
    monkeypatch.setattr(market_data, "CACHE_ENABLED", True)
    return tmp_path


def test_build_holdings_skips_etf_when_fetch_fails_and_no_cache(
    isolated_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(provider, "fetch_etf_holdings", _raise_value_error)
    monkeypatch.setattr(provider, "fetch_company_profile", lambda symbol: {"sector": "Technology", "pe": None})

    issues: list[DataIssue] = []
    holdings = _build_holdings([{"ticker": "QQQ", "quantity": 5}], issues)

    assert holdings == []
    assert issues == [{"code": "etf_excluded", "etf": "QQQ", "reason": "fetch_error"}]


# --- _weight_by_exposure --------------------------------------------------


@pytest.fixture
def holdings_two_etfs_with_overlap() -> list[Holding]:
    return [
        make_holding("NVDA", "NVIDIA Corp", 0.30, 400.0, "VOO", 10, "Technology", pe=45.2),
        make_holding("MSFT", "Microsoft Corp", 0.20, 400.0, "VOO", 10, "Technology", pe=30.1),
        make_holding("NVDA", "NVIDIA Corp", 0.25, 300.0, "QQQ", 20, "Technology", pe=45.2),
        make_holding("AAPL", "Apple Inc", 0.15, 300.0, "QQQ", 20, "Technology", pe=None),
    ]


def test_weight_by_exposure_computes_dollar_exposure_per_symbol(
    holdings_two_etfs_with_overlap: list[Holding],
) -> None:
    result = {e["symbol"]: e for e in _weight_by_exposure(holdings_two_etfs_with_overlap)}

    assert result["NVDA"]["exposure_by_etf"] == pytest.approx({"VOO": 1200.0, "QQQ": 1500.0})
    assert result["MSFT"]["exposure_by_etf"] == pytest.approx({"VOO": 800.0})
    assert result["AAPL"]["exposure_by_etf"] == pytest.approx({"QQQ": 900.0})


def test_weight_by_exposure_single_etf_holding_has_one_entry(
    holdings_two_etfs_with_overlap: list[Holding],
) -> None:
    result = {e["symbol"]: e for e in _weight_by_exposure(holdings_two_etfs_with_overlap)}

    assert len(result["MSFT"]["exposure_by_etf"]) == 1


def test_weight_by_exposure_overlap_sums_total_exposure_across_etfs(
    holdings_two_etfs_with_overlap: list[Holding],
) -> None:
    result = {e["symbol"]: e for e in _weight_by_exposure(holdings_two_etfs_with_overlap)}

    nvda = result["NVDA"]
    assert nvda["total_exposure"] == pytest.approx(1200.0 + 1500.0)
    assert set(nvda["exposure_by_etf"]) == {"VOO", "QQQ"}


def test_weight_by_exposure_carries_pe_as_a_company_level_fact(
    holdings_two_etfs_with_overlap: list[Holding],
) -> None:
    result = {e["symbol"]: e for e in _weight_by_exposure(holdings_two_etfs_with_overlap)}

    assert result["NVDA"]["pe"] == 45.2
    assert result["MSFT"]["pe"] == 30.1
    assert result["AAPL"]["pe"] is None


# --- _fetch_by_etf --------------------------------------------------


def test_fetch_by_etf_collects_successful_results_keyed_by_etf() -> None:
    result = _fetch_by_etf(["VOO", "QQQ"], lambda etf, issues: etf.lower(), "holdings", [])

    assert result == {"VOO": "voo", "QQQ": "qqq"}


def test_fetch_by_etf_skips_etf_whose_fetch_raises() -> None:
    def fetch(etf: str, issues: list[DataIssue]) -> str:
        if etf == "BAD":
            raise ValueError("boom")
        return etf

    issues: list[DataIssue] = []
    result = _fetch_by_etf(["VOO", "BAD"], fetch, "equity_holdings", issues)

    assert result == {"VOO": "VOO"}
    assert issues == [{"code": "dataset_omitted", "etf": "BAD", "dataset": "equity_holdings"}]


# --- build_context --------------------------------------------------


@pytest.fixture
def mock_holdings_pipeline(monkeypatch: pytest.MonkeyPatch) -> tuple[list[Holding], list[DataIssue]]:
    holdings = [
        make_holding("NVDA", "NVIDIA Corp", 0.30, 400.0, "VOO", 10, "Technology"),
        make_holding("MSFT", "Microsoft Corp", 0.20, 400.0, "VOO", 10, "Technology"),
    ]
    build_issues: list[DataIssue] = [{"code": "etf_excluded", "etf": "BAD", "reason": "fetch_error"}]
    weighted: list[ExposureBySymbol] = [
        {
            "symbol": "NVDA",
            "name": "NVIDIA Corp",
            "sector": "Technology",
            "pe": None,
            "total_exposure": 1200.0,
            "exposure_by_etf": {"VOO": 1200.0},
        }
    ]


    def fake_build_holdings(portfolio: list[Position], issues: list[DataIssue]) -> list[Holding]:
        issues.extend(build_issues)
        return holdings

    monkeypatch.setattr(context, "_build_holdings", fake_build_holdings)
    monkeypatch.setattr(context, "_weight_by_exposure", lambda h: weighted)
    # keep build_context hermetic: no real yfinance/cache calls for the
    # per-ETF datasets these tests don't care about.
    monkeypatch.setattr(context, "get_asset_classes", _raise_value_error)
    monkeypatch.setattr(context, "get_equity_holdings", _raise_value_error)

    return holdings, build_issues


def test_build_context_total_usd_exposure_matches_sum_of_etf_usd_exposure(
    mock_holdings_pipeline: tuple[list[Holding], list[DataIssue]],
) -> None:
    portfolio: list[Position] = [{"ticker": "VOO", "quantity": 10}, {"ticker": "BAD", "quantity": 5}]

    ctx = build_context(portfolio)

    assert ctx["total_usd_exposure"] == pytest.approx(sum(ctx["etf_usd_exposure"].values()))


def test_build_context_assembles_all_fields_from_the_pipeline(
    mock_holdings_pipeline: tuple[list[Holding], list[DataIssue]],
) -> None:
    holdings, build_issues = mock_holdings_pipeline
    portfolio: list[Position] = [{"ticker": "VOO", "quantity": 10}, {"ticker": "BAD", "quantity": 5}]

    ctx = build_context(portfolio)

    assert ctx["holdings"] == holdings
    # the fixture makes both per-ETF datasets fail for VOO, so those omissions
    # are reported after the issues from building the holdings
    assert ctx["issues"] == build_issues + [
        {"code": "dataset_omitted", "etf": "VOO", "dataset": "asset_classes"},
        {"code": "dataset_omitted", "etf": "VOO", "dataset": "equity_holdings"},
    ]
    assert ctx["etf_usd_exposure"] == {"VOO": pytest.approx(4000.0)}


def test_build_context_populates_per_etf_market_data(monkeypatch: pytest.MonkeyPatch) -> None:
    holdings = [make_holding("NVDA", "NVIDIA Corp", 0.30, 400.0, "VOO", 10, "Technology")]
    monkeypatch.setattr(context, "_build_holdings", lambda portfolio, issues: holdings)
    monkeypatch.setattr(context, "_weight_by_exposure", lambda h: [])

    voo_asset_class: AssetClassRaw = {
        "stock_pct": 90.0,
        "bond_pct": 5.0,
        "cash_pct": 5.0,
        "preferred_pct": 0.0,
    }
    monkeypatch.setattr(context, "get_asset_classes", lambda etf, issues: voo_asset_class)
    monkeypatch.setattr(context, "get_equity_holdings", _raise_value_error)

    ctx = build_context([{"ticker": "VOO", "quantity": 10}])

    assert ctx["asset_classes"] == {"VOO": voo_asset_class}
    assert ctx["equity_holdings"] == {}


def test_build_context_omits_etf_from_asset_classes_when_its_fetch_fails_but_keeps_others(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    holdings = [
        make_holding("NVDA", "NVIDIA Corp", 0.30, 400.0, "VOO", 10, "Technology"),
        make_holding("MSFT", "Microsoft Corp", 0.20, 300.0, "QQQ", 20, "Technology"),
    ]
    monkeypatch.setattr(context, "_build_holdings", lambda portfolio, issues: holdings)
    monkeypatch.setattr(context, "_weight_by_exposure", lambda h: [])

    voo_asset_class: AssetClassRaw = {
        "stock_pct": 90.0,
        "bond_pct": 5.0,
        "cash_pct": 5.0,
        "preferred_pct": 0.0,
    }

    def fake_get_asset_classes(etf: str, issues: list[DataIssue]) -> AssetClassRaw:
        if etf == "QQQ":
            raise ValueError("boom")
        return voo_asset_class

    monkeypatch.setattr(context, "get_asset_classes", fake_get_asset_classes)
    monkeypatch.setattr(context, "get_equity_holdings", _raise_value_error)

    portfolio: list[Position] = [{"ticker": "VOO", "quantity": 10}, {"ticker": "QQQ", "quantity": 20}]
    ctx = build_context(portfolio)

    assert ctx["asset_classes"] == {"VOO": voo_asset_class}


# --- _unique_issues / repeated tickers -------------------------------


def test_unique_issues_keeps_the_first_per_code_etf_and_dataset() -> None:
    issues: list[DataIssue] = [
        {"code": "stale_cache", "etf": "VOO", "dataset": "holdings", "age_days": 4},
        {"code": "stale_cache", "etf": "VOO", "dataset": "holdings", "age_days": 5},
        {"code": "stale_cache", "etf": "VOO", "dataset": "asset_classes", "age_days": 4},
        {"code": "etf_excluded", "etf": "VOO", "reason": "not_found"},
        {"code": "etf_excluded", "etf": "VOO", "reason": "fetch_error"},
    ]

    assert _unique_issues(issues) == [issues[0], issues[2], issues[3]]


def test_build_context_reports_a_repeated_failing_ticker_once(monkeypatch: pytest.MonkeyPatch) -> None:
    def not_found(ticker: str, issues: list[DataIssue]) -> list[RawHolding]:
        raise provider.ETFNotFoundError("Ticker not found")

    monkeypatch.setattr(context, "get_etf_holdings", not_found)
    portfolio: list[Position] = [{"ticker": "VOO", "quantity": 1}, {"ticker": "VOO", "quantity": 2}]

    ctx = build_context(portfolio)

    assert ctx["issues"] == [{"code": "etf_excluded", "etf": "VOO", "reason": "not_found"}]


def test_build_holdings_reports_stale_company_profiles_once_per_etf(
    isolated_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # VOO's two holdings have expired profiles in the cache and the refetch fails
    monkeypatch.setattr("app.services.cache.time.time", lambda: 1_000.0)
    for symbol in ("NVDA", "MSFT"):
        market_data._company_profile_cache.set(symbol, {"sector": "Technology", "pe": 30.0})
    monkeypatch.setattr(
        "app.services.cache.time.time",
        lambda: 1_000.0 + market_data.CACHE_TTL_SECONDS + 1.0,
    )
    monkeypatch.setattr(context, "get_etf_holdings", _fake_get_etf_holdings)
    monkeypatch.setattr(provider, "fetch_company_profile", _raise_value_error)
    issues: list[DataIssue] = []

    holdings = _build_holdings([{"ticker": "VOO", "quantity": 1}], issues)

    assert {h["sector"] for h in holdings} == {"Technology"}
    assert _unique_issues(issues) == [
        {"code": "stale_cache", "etf": "VOO", "dataset": "company_profiles", "age_days": 3}
    ]


def test_build_holdings_reports_failed_company_profiles_once_per_etf(
    isolated_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(context, "get_etf_holdings", _fake_get_etf_holdings)
    monkeypatch.setattr(provider, "fetch_company_profile", _raise_value_error)
    issues: list[DataIssue] = []

    holdings = _build_holdings([{"ticker": "VOO", "quantity": 1}], issues)

    assert {h["sector"] for h in holdings} == {"Unavailable"}
    assert _unique_issues(issues) == [{"code": "dataset_omitted", "etf": "VOO", "dataset": "company_profiles"}]


def test_weight_by_exposure_prefers_a_real_sector_over_a_placeholder_from_another_etf() -> None:
    holdings = [
        make_holding("NVDA", "NVIDIA Corp", 0.30, 400.0, "VOO", 10, "Unavailable", pe=None),
        make_holding("NVDA", "NVIDIA Corp", 0.25, 300.0, "QQQ", 20, "Technology", pe=45.2),
    ]

    result = _weight_by_exposure(holdings)

    assert result[0]["sector"] == "Technology"
    assert result[0]["pe"] == 45.2


def test_weight_by_exposure_keeps_the_first_real_sector_when_a_later_holding_is_a_placeholder() -> None:
    holdings = [
        make_holding("NVDA", "NVIDIA Corp", 0.30, 400.0, "VOO", 10, "Technology", pe=45.2),
        make_holding("NVDA", "NVIDIA Corp", 0.25, 300.0, "QQQ", 20, "Unavailable", pe=None),
    ]

    result = _weight_by_exposure(holdings)

    assert result[0]["sector"] == "Technology"
    assert result[0]["pe"] == 45.2
