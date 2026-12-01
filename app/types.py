from typing import Literal, NotRequired, TypedDict

OverweightLevel = Literal["normal", "moderate", "high"]
"""How far something's real USD exposure sits above its "fair share" (total
USD of its comparison universe / number of distinct items in it) — under a
moderate multiplier is "normal", between moderate and high is "moderate",
at or above the high multiplier is "high". The exact multipliers are
insight-specific (see e.g. `app/metrics/concentration.py`,
`app/metrics/sector_exposure.py`), not fixed by this shared type."""


class Position(TypedDict):
    ticker: str
    quantity: float


class RawHolding(TypedDict):
    Symbol: str
    Name: str
    holding_percent: float
    etf_price: float


UNKNOWN_SECTOR = "Unknown"
"""Sector of a company the provider answered for but has no sector for."""

UNAVAILABLE_SECTOR = "Unavailable"
"""Sector of a company whose lookup failed with nothing cached. Neither this nor
`UNKNOWN_SECTOR` is a real sector: no metric may group by them as one (#30)."""

NO_SECTOR = (UNKNOWN_SECTOR, UNAVAILABLE_SECTOR)
"""The two placeholders, for code that must treat both as "no sector"."""


class CompanyProfile(TypedDict):
    """Normalized project shape returned by `fetch_company_profile`."""

    sector: str
    pe: float | None
    """Trailing P/E, or `None` when yfinance has no meaningful value for the
    symbol (e.g. an unprofitable company) — a real "not applicable", not a
    missing value to guess at."""


class Holding(RawHolding):
    sector: str
    pe: float | None
    etf: str
    quantity: float


class ExposureBySymbol(TypedDict):
    symbol: str
    name: str
    sector: str
    pe: float | None
    total_exposure: float
    exposure_by_etf: dict[str, float]


class SectorAccumulator(TypedDict):
    sector: str
    total_exposure: float
    exposure_by_etf: dict[str, float]


class SectorExposure(TypedDict):
    sector: str
    total_exposure: float
    percent: float
    exposure_by_etf: dict[str, float]
    exposure_pct_by_etf: dict[str, float]
    """Same keys as `exposure_by_etf`, values as % of this sector's own
    `total_exposure` (not the portfolio total) — which ETFs drive this
    sector's weight, and by how much, without the LLM dividing anything."""
    concentration_level: OverweightLevel


class SilentOverlapSector(TypedDict):
    sector: str
    etf_count: int


class SectorNarrationPlan(TypedDict):
    """Which points the sector_exposure narration makes, decided in code; empty lists mean "skip that point"."""

    high: list[str]
    moderate: list[str]
    silent_overlap: list[SilentOverlapSector]
    missing: list[str]
    diversify_toward: list[str]


Language = Literal["es", "en"]
"""Language of the narrations, chosen per request. Each language has its own
prompts under `app/narration/prompts/<language>/`."""

DEFAULT_LANGUAGE: Language = "es"
"""Used when a request does not say: the language the app always narrated in."""


NarrationError = Literal["no_data", "llm_error", "empty_response", "narrator_error", "prompt_too_long"]
"""Why a narration has `available: False`: `no_data` (the insight's data was
missing, no prompt was built), `llm_error` (the Ollama call failed),
`empty_response` (Ollama answered with empty text), `narrator_error` (the
insight's own `narrate()` raised), `prompt_too_long` (the prompt does not fit
the largest context the app allows, so the model was not called). The
underlying exception message goes to the log only, never into the response."""


class LLMAnalysis(TypedDict):
    summary: str
    available: bool
    error: NotRequired[NarrationError]
    """Only present when `available` is False."""
    prompt: NotRequired[str]
    """The exact text sent to Ollama. Absent when no prompt was built
    (`no_data`, `narrator_error`). Goes to the runs log; `/analyze` removes it
    from the response."""


class RunPair(TypedDict):
    """One insight's prompt and the model's answer, inside a `RunRecord`."""

    insight: str
    """Name of the narrated insight (e.g. `"overlap"`), not the answer."""
    prompt: str | None
    """Exact text sent to Ollama; `None` when no prompt was built."""
    summary: str
    """The model's answer, or the placeholder text when it failed."""
    available: bool
    error: NarrationError | None
    """`None` when `available` is True."""


class GitState(TypedDict):
    """Which version of the code ran; every field is `None` when git isn't usable."""

    commit: str | None
    """Short git hash of HEAD."""
    dirty: bool | None
    """Whether the working tree differed from `commit`: tracked files changed
    or untracked (non-ignored) files present. The changes themselves are not
    stored, so a dirty run can't be fully reproduced from the log; its
    `prompt` is."""


class RunRecord(GitState):
    """One line of the runs log (`app/services/runs_log.py`): a single run.

    The code-version fields (`commit`, `dirty`) are documented on `GitState`.
    """

    timestamp: str
    """UTC, ISO 8601."""
    source: Literal["analyze", "preview"]
    """`analyze`: a full `/analyze` request (5 pairs). `preview`: a single
    insight run through `scripts/preview_narration.py` (1 pair)."""
    input: str | None
    """Uploaded CSV filename (`analyze`) or fixture path (`preview`)."""
    model: str
    """Ollama model name used for the run."""
    label: str | None
    """Free-text note; only set by `scripts/preview_narration.py --label`."""
    pairs: list[RunPair]
    """One per narrated insight; see `RunPair` for what each field means."""


# --- data diagnosis (#29) -------------------------------------------------
# Spec of how `/analyze` reports degraded data. The choice and its rejected
# alternatives are in docs/DECISIONS.md; this is the field-by-field reference.

DataStatus = Literal["ok", "degraded"]
"""Overall state of the data behind a response. `ok`: every external fetch
succeeded with fresh data. `degraded`: the response was produced, but at least
one `DataIssue` applies. A request where nothing could be fetched at all is
not a third value: it is the 502, whose body carries the same `issues`."""

ETFDataset = Literal["holdings", "asset_classes", "equity_holdings", "company_profiles"]
"""The datasets fetched from the market data provider for an ETF. The first
three are the ETF's own; `company_profiles` is the sector/P/E lookup of each of
its holdings, so an issue about it names the ETF whose holdings used it. A
lookup that fails with nothing cached is reported as `dataset_omitted`, and its
holding gets sector `UNAVAILABLE_SECTOR`; one that fails with an expired copy
cached is reported as `stale_cache`."""


class ETFExcludedIssue(TypedDict):
    """The ETF is out of the whole analysis: none of its holdings were fetched."""

    code: Literal["etf_excluded"]
    etf: str
    reason: Literal["not_found", "fetch_error", "no_holdings"]
    """`not_found`: the ticker is invalid or delisted — the user should fix or
    replace it. `fetch_error`: a transient failure — retrying may work.
    `no_holdings`: the fetch succeeded but the provider returned no holdings."""


class DatasetOmittedIssue(TypedDict):
    """The ETF is in the analysis, but one of its datasets could not be fetched,
    so the metrics that read `dataset` were computed over fewer ETFs than the
    portfolio has. For `company_profiles` it means some of the ETF's holdings
    have no sector or P/E (sector `UNAVAILABLE_SECTOR`)."""

    code: Literal["dataset_omitted"]
    etf: str
    dataset: ETFDataset


class StaleCacheIssue(TypedDict):
    """A refetch failed and an expired cached copy of `dataset` was used."""

    code: Literal["stale_cache"]
    etf: str
    dataset: ETFDataset
    age_days: int
    """Whole days since the cached copy was written (always past the cache TTL)."""


DataIssue = ETFExcludedIssue | DatasetOmittedIssue | StaleCacheIssue
"""One thing that degraded the data, discriminated by `code`. Every issue names
the `etf` that caused it so the user can correct or replace it. A response has
at most one issue per `code`, `etf` and `dataset`, even when the portfolio
repeats a ticker. No field holds
raw exception text (it goes to the app log, as the narration path already does,
see DECISIONS 2026-10-01). Several issues can apply to the same response, and
the same ETF can appear in more than one. A new failing external call adds a
new `code` here; consumers ignore codes they don't know."""


UploadErrorCode = Literal[
    "empty_file",
    "invalid_csv",
    "missing_columns",
    "duplicate_columns",
    "invalid_format",
    "no_positions",
    "ticker_blank",
    "quantity_blank",
    "quantity_not_finite",
    "quantity_not_positive",
]


class UploadError(TypedDict):
    """Body (`detail`) of a 400 from `/analyze`: why the upload is unusable.

    `code` is what clients act on (the frontend shows its own text for it, in
    the user's language); `message` is the same reason in English, for API
    clients and logs. `line` and `columns` fill in the codes that need them."""

    code: UploadErrorCode
    message: str
    line: NotRequired[int]
    """CSV line (1 = header) of `ticker_blank`, `quantity_blank`, `quantity_not_finite` and `quantity_not_positive`."""
    columns: NotRequired[list[str]]
    """The required columns `missing_columns` did not find, or the names `duplicate_columns` found twice."""


AnalyzeErrorCode = Literal["market_data_failed", "no_holdings"]


class AnalyzeError(TypedDict):
    """Body (`detail`) of a 502 from `/analyze`.

    Same split as `UploadError`: `code` for clients, `message` in English."""

    code: AnalyzeErrorCode
    message: str
    data_status: NotRequired[DataStatus]
    issues: NotRequired[list[DataIssue]]
    """Present when the failure comes from the data itself (no ETF yielded
    holdings): the same `issues` a successful response would carry."""


# --- overlap --------------------------------------------------------------


class SharedHolding(TypedDict):
    symbol: str
    sector: str
    total_exposure: float
    exposure_by_etf: dict[str, float]
    exposure_pct_by_etf: dict[str, float]
    """Same keys as `exposure_by_etf`, values as % of this holding's own
    `total_exposure` (not the portfolio total) — how this one company's
    stake splits dollar-wise across the ETFs that hold it."""


class OverlapByETF(TypedDict):
    etf: str
    retained_if_removed_pct: float
    retained_if_removed_usd: float
    above_portfolio_average: bool
    """Whether this ETF's `retained_if_removed_pct` is strictly above
    `overlap.overall_overlap_pct` — the portfolio-wide baseline, not a
    fixed cutoff."""


class OverlapResult(TypedDict):
    shared_holdings: list[SharedHolding]
    """Sorted by `total_exposure`, largest first."""
    overall_overlap_pct: float
    """% of the portfolio's total USD that sits in companies held by 2+
    ETFs at once (`shared_holdings`' combined `total_exposure` over
    `total_usd_exposure`) — the portfolio-wide headline number, distinct
    from any single ETF's `retained_if_removed_pct`."""


# --- concentration ----------------------------------------------------------


class ConcentrationHolding(TypedDict):
    symbol: str
    sector: str
    total_exposure: float
    pct_of_portfolio: float
    pct_of_sector: float
    etf_count: int
    exposure_by_etf: dict[str, float]
    portfolio_overweight_level: OverweightLevel
    sector_overweight_level: OverweightLevel


class ConcentrationNarrationPlan(TypedDict):
    """Which companies the concentration narration names, decided in code."""

    level: Literal["high", "moderate"]
    flagged_count: int
    examples: list[ConcentrationHolding]


class ConcentrationResult(TypedDict):
    holdings: list[ConcentrationHolding]


class TopHoldingChartEntry(TypedDict):
    symbol: str
    sector: str
    total_exposure: float
    pct_of_portfolio: float
    portfolio_overweight_level: OverweightLevel


class TopHoldingsChartRest(TypedDict):
    total_exposure: float
    pct_of_portfolio: float
    count: int


class TopHoldingsChart(TypedDict):
    top: list[TopHoldingChartEntry]
    rest: TopHoldingsChartRest


# --- asset class ------------------------------------------------------------


class AssetClassRaw(TypedDict):
    """Normalized project shape returned by `fetch_asset_classes` (percent, 0-100)."""

    stock_pct: float
    bond_pct: float
    cash_pct: float
    preferred_pct: float


class AssetClassPortfolio(TypedDict):
    stock_pct: float
    bond_pct: float
    cash_pct: float
    preferred_pct: float


class AssetClassByETF(TypedDict):
    etf: str
    usd_exposure: float
    stock_pct: float
    bond_pct: float
    cash_pct: float
    preferred_pct: float
    bond_usd: float
    cash_usd: float
    preferred_usd: float


class AssetClassCategoryEntry(TypedDict):
    etf: str
    usd: float
    pct_of_category: float


class AssetClassCategoryRest(TypedDict):
    usd: float
    pct_of_category: float
    count: int


class AssetClassCategoryBreakdown(TypedDict):
    """Top-5-contributing-ETFs + everyone else grouped, for one category
    (bond/cash/preferred) — sorted descending by `usd`, `rest` is the tail
    of that same order. Lets narration answer "why do I have so much in
    bonds" by reading this directly, no lookup into `by_etf` needed.
    """

    top: list[AssetClassCategoryEntry]
    rest: AssetClassCategoryRest


class AssetClassResult(TypedDict):
    portfolio: AssetClassPortfolio
    by_etf: list[AssetClassByETF]
    bond_breakdown: AssetClassCategoryBreakdown
    cash_breakdown: AssetClassCategoryBreakdown
    preferred_breakdown: AssetClassCategoryBreakdown


# --- valuation ----------------------------------------------------------


class EquityHoldingsRaw(TypedDict):
    """Normalized project shape returned by `fetch_equity_holdings` (already inverted to P/E)."""

    pe: float


class ValuationWeighted(TypedDict):
    pe: float


class PECompanyEntry(TypedDict):
    symbol: str
    sector: str
    pe: float
    total_exposure: float
    pct_of_portfolio: float


class PEDistributionBin(TypedDict):
    label: str
    min: float | None
    max: float | None
    count: int


class PEDistribution(TypedDict):
    """Company-level P/E distribution — separate from `portfolio_weighted.pe`,
    which is computed at ETF level (yfinance's own fund-level average).
    `median_pe` and the bins are computed here from individual companies, so
    a gap between this and `portfolio_weighted.pe` is expected, not a bug.
    """

    bins: list[PEDistributionBin]
    median_pe: float | None
    companies_with_pe: int
    companies_without_pe: int


class PEExtremes(TypedDict):
    most_expensive: list[PECompanyEntry]
    cheapest: list[PECompanyEntry]


MarketPosition = Literal["below", "in_line", "above"]


class MarketComparison(TypedDict):
    """Company-level median P/E against a fixed market reference P/E."""

    reference_pe: float
    reference_source: str
    position: MarketPosition


class NamedPECompany(TypedDict):
    """A company the valuation narration must name, and which extreme list it comes from."""

    company: PECompanyEntry
    side: Literal["cheapest", "most_expensive"]
    market_position: MarketPosition


class ValuationResult(TypedDict):
    portfolio_weighted: ValuationWeighted
    pe_distribution: PEDistribution
    pe_extremes: PEExtremes
    market_comparison: MarketComparison | None


class MetricStatus(TypedDict):
    available: bool
    reason: NotRequired[str]


class AnalyzeResponse(TypedDict):
    sectors: list[SectorExposure]
    missing_sectors: NotRequired[list[str]]
    overlap: NotRequired[OverlapResult]
    overlap_by_etf: NotRequired[list[OverlapByETF]]
    concentration: NotRequired[ConcentrationResult]
    top_holdings_chart: NotRequired[TopHoldingsChart]
    asset_class: NotRequired[AssetClassResult]
    valuation: NotRequired[ValuationResult]
    data_status: DataStatus
    issues: list[DataIssue]
    metrics_status: dict[str, MetricStatus]
    narration: dict[str, LLMAnalysis]
    """One `LLMAnalysis` per narrated insight, keyed by narrator name (see
    `app/narration/registry.py::run_narrations`) — e.g. `"sector_exposure"`."""