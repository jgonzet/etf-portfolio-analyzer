# Technical Decisions

This log records the non-obvious technical and product decisions behind the
project: what was chosen, what was rejected, and why. It is maintained going
forward by `/close-feature`, and was seeded retroactively by extracting the real
decisions already described in the narrative of `docs/PROGRESS.md` — each entry
cites the `PROGRESS.md` date it came from rather than repeating the full story.
Most recent decision first.

## Insight narration rebuilt as an auto-registering package, one sequential Ollama call per insight
**Date:** 2026-09-26
**Chose:** Replace `app/services/llm.py`'s single hardcoded `_build_prompt`/`analyze_with_llm` (sectors only) with a generic `services/llm.py::generate_narration(prompt) -> LLMAnalysis` (no insight-specific knowledge, just the Ollama call) plus a new `app/narration/` package mirroring `app/metrics/`'s auto-registration: each insight's `narrate(enriched)` self-registers via `@register_narrator(name)`, discovered by `app/narration/__init__.py` (`pkgutil`, same trick as `app/metrics/__init__.py`), orchestrated by `app/narration/registry.py::run_narrations(enriched) -> dict[str, LLMAnalysis]`. `AnalyzeResponse.analysis: LLMAnalysis` became `AnalyzeResponse.narration: dict[str, LLMAnalysis]`, one entry per registered insight — today only `"sector_exposure"`. Both `build_prompt(enriched)` and `narrate(enriched)` take the full enriched dict (not insight-specific typed params), so every future insight's narration module has the exact same external signature. `run_narrations` calls each narrator **sequentially**.
**Rejected:** A single combined prompt narrating every insight in one Ollama call — `docs/INSIGHTS.md` already closed each insight with its own separate draft prompt, so one call per insight (not one giant call) was kept. Concurrent/parallel narrator calls from day one — considered, deferred: simpler to reason about with a single narrator today, and `NarratorFn`'s signature doesn't need to change to add concurrency later, so nothing is lost by waiting.
**Reasoning:** Building the orchestrator now, even with a single insight plugged in, avoids a structural rewrite when insight 2 (overlap) is added — dropping a new `app/narration/<insight>.py` file with its own `@register_narrator` is the only change needed, the same extensibility `app/metrics/` already has for metrics. Sequential execution is a known, deliberate trade-off (worst case grows by ~30s per additional narrated insight); revisiting it once real multi-insight latency is measured is still pending as a to-do, not yet filed as an issue.
**Source:** This session (2026-09-26); `docs/INSIGHTS.md` §1 "Sector exposure" (draft prompt adapted into `app/narration/sector_exposure.py::build_prompt`).

## Narration modules follow one fixed internal shape, defined in code rather than restated here
**Date:** 2026-09-27
**Chose:** Every `app/narration/<insight>.py` follows the same internal structure — not just the external `build_prompt`/`narrate` signature already decided on 2026-09-26, but the shape inside each file too. **The mechanical spec itself lives in `app/narration/__init__.py`'s module docstring, not here** — before writing a new narration module, read that docstring first. Treat it as the default to follow whenever possible, not as a menu: if a new insight genuinely can't fit the shape as written, that's a question for the user before writing the code, with the justification stated — not a silent per-insight variation.
**Rejected:** Leaving each narration module free to structure its own formatting code however it wants, as long as it exposes `build_prompt`/`narrate` — rejected because `sector_exposure.py` (2026-09-26) and `overlap.py` (2026-09-27) converged on the same shape by imitation anyway, which is what surfaced that it wasn't actually written down. Also rejected: writing the shape's specifics out in this entry — a spec restated as prose here would drift from the real one in code the first time an insight needs a legitimate variation, and this log's entries are never rewritten, so keeping the two in sync would mean an ever-growing chain of "Superseded" notes for what is a code-style detail, not a re-decision. Also rejected: pointing at `sector_exposure.py` itself as "the thing to copy" — that forces whoever reads it to reverse-engineer which parts are the shared shape and which are sector_exposure-specific; `__init__.py`'s docstring already draws that line explicitly.
**Reasoning:** The convention needs to be dead simple for a future session to copy without interpretation — that means living where it's mechanically checked against reality (the code itself), not in a second, driftable description. Pointing at it from here instead of restating it works because `docs/DECISIONS.md` is one of the files a new session already reads at the start of any task (see CLAUDE.md's "Workflow"), so the pointer itself is reliably seen even though the spec's content isn't duplicated into it.
**Source:** This session (2026-09-27); `app/narration/__init__.py`; `app/narration/sector_exposure.py`, `app/narration/overlap.py`.

## Valuation narration scoped to P/E only; company-level P/E distribution and extremes added alongside the existing ETF-level ratios
**Date:** 2026-09-17
**Chose:** Add company-level P/E data (`pe_distribution` — fixed-width bins up to a cap plus one open "50+" bucket, `median_pe`, `companies_with_pe`/`companies_without_pe` — and `pe_extremes` — top-5 cheapest/most expensive companies by P/E, each carrying `total_exposure`/`pct_of_portfolio`) to `valuation`, fetched from `market_data_provider.py::fetch_company_profile` (the same call already used for `sector`, so no extra fetch cost). Narration scope decided as **P/E only**: `pb`/`ps`/`pcf` and the ETF-level `spread`/style-outlier angle stay in the dataset, computed and available, but are not narrated for now.
**Rejected:** Narrating all 4 ratios (P/E, P/B, P/S, P/CF) — repeating the same cheap/expensive verdict once per ratio would be redundant, not more informative, since P/E is already the most widely understood of the 4. Also rejected: dropping `pb`/`ps`/`pcf`/`spread` from the response entirely — kept as extra data in case narration extends to them or to ETF-level style-outlier framing later, so no re-design would be needed, just a decision to start narrating them.
**Reasoning:** P/E alone already answers "is this portfolio paying a premium (growth) or trading cheap (value)," and median P/E (company-level) resists being pulled by a few very expensive companies the way the ETF-level dollar-weighted average does — the gap between the two is itself informative, not a bug.
**Source:** PROGRESS.md 2026-09-17 (commits `fe7b3e8`, `70d2f9e`); `docs/INSIGHTS.md` §5 "Valuation profile".

## Asset class rankings replaced by top-5 + rest breakdowns
**Date:** 2026-09-17
**Chose:** Replace the original `bond_ranking`/`cash_ranking`/`preferred_ranking` fields (bare, unordered-value ETF lists) with `bond_breakdown`/`cash_breakdown`/`preferred_breakdown` — each a top-5-by-dollar-amount list plus one aggregated "rest" entry, both already carrying the dollar amount and % share of that category.
**Rejected:** Keeping the original rankings alongside the new breakdowns — the breakdowns strictly supersede them (same ordering, plus the amount/% the old fields didn't have), so nothing would read the old rankings anymore; keeping both would just be dead data.
**Reasoning:** the breakdowns exist to answer a specific follow-up ("why do I have so much in bonds/cash/preferred") on demand — a top-N-plus-rest shape gives that answer directly, with the numbers narration needs already attached, instead of a bare list the LLM would have to reason about unaided.
**Source:** PROGRESS.md 2026-09-17 (commit `2b5bc2c`); `docs/INSIGHTS.md` §4 "Asset class split".

## Holding concentration rebuilt as a fair-share overweight level, replacing the fixed threshold_pct
**Date:** 2026-09-17
**Chose:** Replace `concentration.threshold_pct` (a fixed % cutoff) with `portfolio_overweight_level`/`sector_overweight_level` — Python compares a holding's real USD exposure against a fair-share baseline (that universe's total USD divided by how many distinct holdings are in it — the whole portfolio for the first field, just that sector for the second) and classifies it: under 2x fair share is `"normal"`, 2x–3x is `"moderate"` (border included), 3x or more is `"high"` (border included).
**Rejected:** Keeping a fixed percentage threshold — it would flag a portfolio concentrated in very few holdings on purpose just for being small, regardless of whether that concentration is actually disproportionate given how many holdings exist.
**Reasoning:** relative-to-fair-share is deliberately not a fixed %, so the same mechanism scales correctly whether the portfolio holds 5 companies or 500 — same reasoning later reused for sector-level concentration (see the entry below, 2026-09-18).
**Source:** PROGRESS.md 2026-09-17 (commit `ff29dd7`); `docs/INSIGHTS.md` §3 "Holding concentration".

## Sector concentration rebuilt as a fair-share level; the hardcoded 11-sector reference list lives in sector_exposure.py, not the yfinance-isolation layer
**Date:** 2026-09-18
**Chose:** Two changes to `sector_exposure.py`, done together as part of closing the last of the 5 insights: (1) `concentration_level` ("normal"/"moderate"/"high") **replaces** `is_concentrated`/`CONCENTRATION_THRESHOLD_PERCENT` entirely — same fair-share mechanism as `concentration.py` (a sector's USD exposure vs. `total_usd / sectors actually present`), but with stricter, named-constant multipliers (`SECTOR_MODERATE_MULTIPLIER = 1.5`, `SECTOR_HIGH_MULTIPLIER = 2.0`, vs. concentration's 2x/3x) since there are at most 11 possible sectors rather than potentially hundreds of holdings. (2) A new `missing_sectors` field (plain list of names, no percentages) detects sectors the portfolio has zero exposure to, using a hardcoded reference list of yfinance's own 11 sector names (`KNOWN_SECTORS`, copied from `yfinance.const.SECTOR_INDUSTY_MAPPING` keys, yfinance 1.3.0) — placed directly in `sector_exposure.py`, not `market_data_provider.py`. Since `concentration_level` replaces a field `app/services/llm.py::_build_prompt` already reads in a live, wired prompt, `llm.py` was updated too (marks `[MODERADO]`/`[ALTO]` instead of `[CONCENTRADO]`, drops the fixed-% explanation from the prompt text) — the one deliberate exception to this session's "don't touch llm.py" rule for everything else.
**Rejected:** Keeping `is_concentrated` untouched and adding `concentration_level` alongside it (the pattern used for every other insight this session, e.g. asset_class/valuation keeping old fields and adding new ones) — rejected specifically here because it would leave two overlapping, differently-computed concentration signals on the same insight, when the explicit goal was full alignment with the other 4 insights' single-mechanism shape. Also rejected: putting `KNOWN_SECTORS` in `market_data_provider.py` (the yfinance-isolation layer) — considered first, on the reasoning that its values originate from yfinance. Rejected in favor of keeping it in `sector_exposure.py` because it's insight-specific reference/business-logic data (same category as a threshold constant, not a live API call), matching where `CONCENTRATION_THRESHOLD_PERCENT` already lived in that same file. Also rejected: importing `yfinance.const.SECTOR_INDUSTY_MAPPING` live at runtime — it's an internal implementation detail of the library, not a stable public API, and could change silently on a version bump.
**Reasoning:** the user flagged that neither a fixed threshold nor a fair-share-among-present-sectors check alone answers "which sectors is this portfolio ignoring entirely" — a portfolio can look fine by only evaluating what it holds. Coverage (missing sectors) and concentration (too much in one sector) are two distinct signals, not one. On yfinance: the user is explicitly not committed to staying on yfinance long-term ("no sé hasta qué punto vamos a seguir casados con yfinance"), so isolating anything sourced from it seemed right at first — but the user judged that for *this* constant, keeping insight-specific logic next to the insight that uses it mattered more than that isolation, since it's not a live call this module makes, just a reference table its own calculation needs.
**Source:** This session (2026-09-18), closing the sector_exposure insight — the last of the 5 in the "close the data layer before Fase 2" block of work.

## Portfolio-wide overlap measured as a headline %, not pairwise ETF comparison
**Date:** 2026-09-18
**Chose:** `overlap.overall_overlap_pct` — % of the portfolio's total USD sitting in companies held by 2+ ETFs at once — as the single portfolio-level redundancy number, plus `overlap_by_etf[].above_portfolio_average` (a boolean per ETF, comparing its existing `retained_if_removed_pct` against that new baseline — not a fixed cutoff, and able to flag more than one ETF). Also added `SharedHolding.exposure_pct_by_etf`, the dollar split of a shared holding re-expressed as % of that holding's own total, to back a per-holding pie chart.
**Rejected:** Pairwise ETF-vs-ETF comparison (and any portfolio-wide score built by aggregating pairwise numbers) — both miss the case where an ETF's overlap is spread thin across many other ETFs rather than concentrated in one pair (e.g. 80% covered overall, but no single other ETF individually covers even 10% of it). The existing `retained_if_removed_pct` already avoids this trap by summing coverage from all other ETFs combined per holding, not per pair, so it was kept as the base metric rather than replaced.
**Reasoning:** the user proposed pairwise comparison first, as the most intuitive framing ("how similar is ETF A to ETF B"), but rejected it once the distributed-overlap blind spot was worked through with a concrete example. `overall_overlap_pct` was chosen over averaging `overlap_by_etf`'s per-ETF numbers because "if this ETF were sold" doesn't add up cleanly across ETFs into one portfolio-wide figure, while a plain "% of dollars in shared companies" does, and responds intuitively as ETFs are added or removed while shaping a portfolio.
**Source:** PROGRESS.md 2026-09-18 (commit `ebbd7d4`); `docs/INSIGHTS.md` §2 "Overlap between ETFs".

## Centralize per-ETF market data fetch in build_context instead of inside each metric's compute()
**Date:** 2026-09-16
**Chose:** A generic `_fetch_by_etf(etfs, fetch)` helper in `metrics/context.py` that prefetches `asset_classes`/`equity_holdings`/`fund_operations` for every ETF in the portfolio once, inside `build_context`; `asset_class`, `valuation` and `expense_ratio` now read those dicts off `ctx` instead of calling `market_data.py` themselves. Also moved `get_all_holdings`/`weight_by_exposure` out of `market_data.py` into `context.py` as private helpers (`_build_holdings`/`_weight_by_exposure`) — they were merge/aggregation logic, not fetching, and their only caller was already `build_context`.
**Rejected:** leaving fetch scattered as it was — each of those 3 metrics calling its own `get_X` inside `compute()`. That was the existing pattern, but it broke consistency with `sectors`/`concentration`/`overlap`, which already receive everything pre-built in `ctx`, and spread fetch orchestration across 4 files instead of one. Also rejected: merging `services/` and `metrics/` into a single folder, which was the option the user explicitly asked to evaluate.
**Reasoning:** came out of an architecture evaluation the user asked for directly, on whether `app/services/market_data.py` and `app/metrics/` should be merged into one place. Conclusion: the split itself is sound (services = external I/O boundary, metrics = computation), matching the direction the README already flags as a "known pending item" (formalizing the boundary further, not removing it). The actual problem was two concrete places where the fetch/compute line wasn't respected — this decision closes both. A third point found in the same evaluation (the reverse dependency `services/llm.py` → `metrics/sector_exposure.py`) was explicitly left out of scope: `llm.py` is going to be replaced entirely later.
**Source:** This session (2026-09-16), architecture evaluation requested directly by the user.

## ETF exclusion reason distinguishes not_found from fetch_error, including a plain HTTP 404
**Date:** 2026-09-14
**Chose:** Two typed exceptions (`ETFNotFoundError`, `ETFFetchError`) in `market_data_provider.py`, with a shared classifier (`_classify_fund_data_error`) that treats both a `YFDataException` and an HTTP 404 response as "not found," using a `getattr`-chained check that can't crash on an exception with no `.response` attribute at all (verified against a timeout, a `response=None` exception, an HTTP 500, and the real 404).
**Rejected:** classifying only by `YFDataException` — the first implementation did this and, tested against a genuinely nonexistent ticker, misclassified it as `fetch_error`: yfinance raises a raw `curl_cffi.requests.exceptions.HTTPError` for "ticker doesn't exist," not `YFDataException` (which only fires for a valid ticker that just isn't a fund, e.g. a stock).
**Reasoning:** the whole point of the not_found/fetch_error split is telling the user "this ticker doesn't exist" apart from "we couldn't reach yfinance right now" — getting the actual not-found case wrong would have defeated the feature silently (no crash, just a misleading label).
**Source:** PROGRESS.md 2026-09-14.

## etf_usd_exposure computed as quantity × etf_price, not summed from ExposureBySymbol
**Date:** 2026-09-14
**Chose:** Derive each ETF's real USD exposure from the portfolio's `quantity` and the ETF's `etf_price` (both already available), used to weight the `asset_class`, `valuation`, and `expense_ratio` metrics.
**Rejected:** summing `exposure_by_etf` across `ExposureBySymbol` — the more obvious reuse of already-computed data, but `ExposureBySymbol` only covers yfinance's top-10 holdings per ETF, so it systematically underestimates a fund's real position size.
**Reasoning:** caught during plan review, before implementation. The two numbers can diverge a lot (a fund's top-10 often covers a small fraction of its real composition), and the bug would have been silent — no crash, just every USD-weighted percentage quietly wrong.
**Source:** PROGRESS.md 2026-09-14.

## Metrics run through a shared context and an auto-registering decorator, not main.py-orchestrated calls
**Date:** 2026-09-14
**Chose:** An `app/metrics/` package where each module registers a `compute(ctx)` function via `@register_metric`, discovered automatically at import time via `pkgutil.iter_modules` (no hand-maintained import list); every metric receives the same `MetricContext` built once per request rather than each other's output; a metric's returned dict merges flat into the top-level response instead of nesting under its registration name; a metric that raises is isolated and marked unavailable in `metrics_status`, without taking down the rest of `/analyze`.
**Rejected:** a hand-maintained import list in `__init__.py` (defeats the point of not touching a central file to add a metric); piping each metric's output into the next progressively (none of the 5 insights actually depend on another's output — they only share the same base data, so chaining would just couple execution order for no reason); nesting every result under its registration key (breaks for `overlap`, which needs two sibling top-level keys: `overlap` and `overlap_by_etf`); letting one metric's exception crash `/analyze` (a broken new metric shouldn't take down sector exposure, which already worked before this change).
**Reasoning:** matches the project's existing tolerance for partial failure (`analysis.available`, stale-cache-on-fetch-failure) and keeps `main.py` genuinely ignorant of which metrics exist, per the explicit requirement that adding a metric touch no other file.
**Source:** PROGRESS.md 2026-09-14.

## Disk-backed cache behind a swappable backend, lazy refresh, stale-on-error
**Date:** 2026-09-03
**Chose:** One JSON file per cache (`etf_holdings.json`, `sectors.json`) behind a `CacheBackend` Protocol (`get` / `get_stale` / `set`); on-demand population (no warming); on a failed refetch of an expired entry, serve the stale value and log a warning instead of failing.
**Rejected:** SQLite / Redis / a containerized DB (premature for a single-user local MVP — the Protocol keeps that swap cheap later); a cron cache-warming job (deferred to multi-user deploy); returning 502 when a refetch errors (slightly stale data beats a hard failure for this use case).
**Reasoning:** The pain was re-hitting yfinance on every `/analyze` (minutes per run) while iterating the LLM prompt, where the market data doesn't change. A flat JSON file is the simplest thing that survives restarts; the Protocol seam means `market_data.py` never changes when the backend does.
**Source:** PROGRESS.md 2026-09-03 "Cache en disco de holdings de ETF y lookups de sector".

## Isolate the yfinance coupling in a provider module, defer the formal interface
**Date:** 2026-09-03
**Chose:** Move every yfinance-touching call into `app/services/market_data_provider.py` as plain module functions (`fetch_etf_holdings`, `fetch_sector`) that return the project's normalized shapes.
**Rejected:** A formal `MarketDataProvider` ABC/Protocol with more than one implementation, and a richer data contract (full holdings instead of yfinance's top-10) — both deferred until a replacement data source is actually chosen.
**Reasoning:** The cache must not depend on yfinance's response format. A module seam delivers that decoupling now; the abstraction layer is only worth building against a real second implementation.
**Source:** PROGRESS.md 2026-09-03 (same entry).

## Vanilla static frontend served by the API; blocking LLM call offloaded to a threadpool
**Date:** 2026-09-01
**Chose:** Hand-written `index.html` / `style.css` / `app.js` under `app/static/`, served same-origin by FastAPI (no CORS, no build step); the sync `analyze_with_llm` call wrapped in `await run_in_threadpool(...)`.
**Rejected:** An SPA framework with a build pipeline (overkill for a CSV upload plus a two-column table); rewriting `llm.py` as async or adopting an async Ollama client (would couple the LLM layer to the event loop for no gain at this scale).
**Reasoning:** Keep the surface minimal and `llm.py` a plain sync module; the AnyIO threadpool (~40 threads) is enough to stop one blocking Ollama call from freezing the event loop.
**Source:** PROGRESS.md 2026-09-01 "LLM en threadpool + frontend estático mínimo".

## Qualitative analysis via a local Ollama model, always connected externally
**Date:** 2026-08-27
**Chose:** Call Ollama through `ollama.Client(host=OLLAMA_HOST, timeout=30)` with `OLLAMA_MODEL`, both env vars read per request; the Dockerfile builds the app only and never bundles Ollama; a broad `except Exception` returns `analysis.available: false` so `/analyze` still answers 200.
**Rejected:** A hosted LLM API (OpenAI etc.) — wanted local and free, no per-call cost; bundling the model into the app image — app and model are meant to run on separate machines; letting an LLM failure propagate to the route — the numeric analysis is still useful without the summary.
**Reasoning:** The LLM is an enhancement, not a dependency of the core pipeline; an external connection keeps the app image small and portable.
**Source:** PROGRESS.md 2026-08-27 "Cierre del MVP: análisis con LLM (Ollama)…".

## Concentration threshold as a Python constant; no concrete ticker recommendations
**Date:** 2026-08-27
**Chose:** A `CONCENTRATION_THRESHOLD_PERCENT = 35.0` constant in `llm.py`; the prompt is deliberately written not to recommend specific tickers/ETFs.
**Rejected:** Recommending concrete rebalancing instruments — would need a per-sector instrument catalog that doesn't exist yet.
**Reasoning:** Keep the tunable risk criterion in code where it's visible and testable; scope the LLM to qualitative direction only. Fuller deterministic/LLM split — not asking the model to rank or check the threshold at all — is documented direction on the `llm/prompt-and-agents` branch, not yet done: the current prompt still asks the model to flag the threshold. — *Resolved 2026-09-16: `is_concentrated` is now computed in `sector_exposure.py`, and the prompt only interprets sectors already flagged, without judging the threshold itself. See PROGRESS.md 2026-09-16.* — *Superseded 2026-09-18: the fixed `CONCENTRATION_THRESHOLD_PERCENT` (a flat 35% of the whole portfolio) was itself replaced by `concentration_level`, a fair-share comparison against the sectors actually present — see the "Sector concentration rebuilt as a fair-share level..." entry above.*
**Source:** PROGRESS.md 2026-08-27; see also 2026-09-01.

## TypedDicts for the pipeline shapes, incremental non-strict mypy
**Date:** 2026-08-21
**Chose:** A `TypedDict` for every dict shape flowing through `/analyze` (`Position` → `RawHolding` → `Holding` → `ExposureBySymbol` → `SectorExposure`) in `app/types.py`; mypy with `ignore_missing_imports = true` and `disallow_untyped_defs = false`.
**Rejected:** dataclasses or Pydantic models — the pipeline passes plain dicts straight from `df.to_dict()` and `{**raw, ...}` merges, so switching types would change runtime data flow; strict whole-project mypy — too heavy for an MVP.
**Reasoning:** Type the shapes that already exist without touching runtime; let mypy validate only where annotations are present and grow coverage incrementally.
**Source:** PROGRESS.md 2026-08-21 "Tipado del pipeline de /analyze con TypedDicts + CI".

## Test pipeline logic in isolation with mocked providers
**Date:** 2026-08-23
**Chose:** Unit-test the four pipeline functions with hand-built CSVs/dicts; mock `get_etf_holdings` / `get_sector` via `monkeypatch.setattr` on the `market_data` module; compare dollar amounts with `pytest.approx`.
**Rejected:** Integration tests against the live yfinance API, or the `/analyze` route via FastAPI `TestClient` — slow, network-dependent, non-deterministic.
**Reasoning:** Fast, deterministic feedback on the parsing/aggregation logic, which is where the bugs are. Partially extended 2026-09-08: the disk-cache orchestration got integration-style tests, still with a mocked provider.
**Source:** PROGRESS.md 2026-08-23 "Tests unitarios del pipeline de /analyze"; 2026-09-08.
