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


NarrationError = Literal["no_data", "llm_error", "empty_response", "narrator_error"]
"""Why a narration has `available: False`: `no_data` (the insight's data was
missing, no prompt was built), `llm_error` (the Ollama call failed),
`empty_response` (Ollama answered with empty text), `narrator_error` (the
insight's own `narrate()` raised). The underlying exception message goes to
the log only, never into the response."""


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
    or untracked files present."""
    diff: str | None
    """`git diff HEAD` when tracked files changed, else `None`. With `commit`
    it reproduces the tracked code that ran."""
    untracked: list[str] | None
    """Paths of untracked, non-ignored files present at the time (empty list
    when none). Only the names are stored, not the contents, so a run with
    any of them can't be fully reproduced from the log."""


class RunRecord(GitState):
    """One line of the runs log (`app/services/runs_log.py`): a single run.

    The code-version fields (`commit`, `dirty`, `diff`, `untracked`) are
    documented on `GitState`.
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


class ExcludedETF(TypedDict):
    ticker: str
    reason: Literal["not_found", "fetch_error"]
    detail: str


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
    """Normalized project shape returned by `fetch_equity_holdings` (already inverted to PE/PB/PS/PCF)."""

    pe: float
    pb: float
    ps: float
    pcf: float


class ValuationByETF(TypedDict):
    etf: str
    pe: float
    pb: float
    ps: float
    pcf: float
    usd_exposure: float


class ValuationWeighted(TypedDict):
    pe: float
    pb: float
    ps: float
    pcf: float


class ValuationSpreadPoint(TypedDict):
    etf: str
    value: float


class ValuationSpreadMetric(TypedDict):
    min: ValuationSpreadPoint
    max: ValuationSpreadPoint
    delta: float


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


class ValuationResult(TypedDict):
    by_etf: list[ValuationByETF]
    portfolio_weighted: ValuationWeighted
    spread: dict[str, ValuationSpreadMetric]
    pe_distribution: PEDistribution
    pe_extremes: PEExtremes


# --- expense ratio (supporting data, not narrated) --------------------------


class FundOperationsRaw(TypedDict):
    """Normalized project shape returned by `fetch_fund_operations` (percent, 0-100)."""

    expense_ratio_pct: float


class ExpenseRatioByETF(TypedDict):
    etf: str
    expense_ratio_pct: float
    usd_exposure: float
    annual_cost_usd: float


class ExpenseRatioResult(TypedDict):
    by_etf: list[ExpenseRatioByETF]
    portfolio_weighted_avg_pct: float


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
    expense_ratio: NotRequired[ExpenseRatioResult]
    excluded_etfs: list[ExcludedETF]
    metrics_status: dict[str, MetricStatus]
    narration: dict[str, LLMAnalysis]
    """One `LLMAnalysis` per narrated insight, keyed by narrator name (see
    `app/narration/registry.py::run_narrations`) — e.g. `"sector_exposure"`."""