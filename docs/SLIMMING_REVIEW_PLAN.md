# Slimming review plan

Walkthrough of the app as it is today plus the open issues, looking for
redundancy and over-engineering. Goal: a simpler app without losing
robustness. Nothing is changed during the walkthrough; each stage ends with a
list of cut candidates (what is gained, what is lost), and only after that do
we decide what to execute.

## 1. Overall map of the pieces [RESOLVED]

Flow: CSV → `parse_portfolio` → `build_context` → `run_all` (6 metrics) →
`run_narrations` (5 narrators, sequential) → `log_run` → response. `main.py`
only orchestrates. Layers: `services/` (outside world), `metrics/` (calculation),
`narration/` (LLM wording), `types.py` (all TypedDicts), `static/` (frontend).

Observations carried to later stages:
- `metrics/registry.py` and `narration/registry.py` are near-identical
  auto-registration mechanisms (decorator + dict + `pkgutil`), ~130 lines in
  total; each narrator has exactly one sibling metric. (stage 4)
- `_fetch_by_etf` (`context.py`) swallows every exception silently: this is the
  behavior #29 wants to change, so it gets fixed, not cut. (stage 3)
- `main.py` puts the raw exception text in the 502 detail
  (`f"...: {e}"`), while the narration path deliberately never exposes
  exception messages (see DECISIONS.md). Inconsistent; relevant to #29. (stage 5)
- The frontend renders little of what the backend computes (#16). To verify:
  which computed fields nothing consumes at all. (stage 5)

## 2. Data input: parser, market_data_provider, cache, market_data [OPEN]

Layers: `context.py` → `market_data.py` → `cache.py` (disk) and
`market_data_provider.py` (yfinance). Read in full on 2026-10-01.

### Cut candidates
- **A. One generic helper for cache → fetch → stale fallback → set.**
  `market_data.py` repeats that pattern five times (profile, holdings, asset
  classes, equity holdings, fund operations). Gain: ~100 lines, and #29 (report
  stale cache served) becomes a change in one place instead of five. Risk: low,
  `tests/test_market_data.py` pins the behavior. Decision: pending.
- **B. Parser: fix or drop the dead `isnull()` check.** After `.astype(str)` an
  empty value becomes the text `"nan"`, so the check can never fire. Decision: pending.

### Keep (worth recording why)
- `not_found` vs `fetch_error` classifier: real value, found by a real failure.
- Atomic cache write and the `CacheBackend` Protocol: 8 lines, cheap.

### Things to verify before concluding anything
- **Network round trips.** `asset_classes`, `equity_holdings` and
  `fund_operations` each build a new `yf.Ticker` per ETF: possibly 3 fetches
  where 1 would do. Performance, not simplicity; measure before proposing.
- **Cache write cost.** Every `set` rewrites the whole JSON file. On a cold
  start with many symbols, `company_profiles.json` is rewritten once per
  symbol. Not measured.
- **`get_company_profile` differs from the other four** (no stale-copy warning,
  returns `Unknown`/`None` instead of re-raising). Accidental or intentional?
  Overlaps with #30.
- **`fetch_etf_holdings` calls `etf.info` twice, outside the `try`.** A failure
  there bypasses `_classify_fund_data_error` and surfaces as a raw exception.
  And if neither `regularMarketPrice` nor `previousClose` exists, `etf_price`
  would be `None` although typed as `float`. Neither case checked.
- **`fetch_equity_holdings` does `1 / float(...)`** outside the `try`: a ratio
  of 0 would raise `ZeroDivisionError` unclassified (then be swallowed by
  `_fetch_by_etf`). Not checked.
- **Parser gaps:** negative or zero quantities, empty CSV, blank ticker rows.
  Which of these are worth a 400 and which are fine to let through?
- **Cache config is read at import time** and `CACHE_ENABLED` is checked ten
  times across the five getters (goes away with candidate A, if taken).
- **Five cache files vs one.** Is there a reason beyond convenience?
- **Stale entries are never evicted** and a corrupt cache file is silently
  treated as empty. Probably fine for an MVP; confirm it isn't hiding a
  problem.
- **Stale doc references in code:** `market_data_provider.py` points to
  `docs/insights.md` (the file is `docs/INSIGHTS.md`) and its module docstring
  still says it returns `list[RawHolding]`, `str` (it now has five functions
  with other shapes).
- **Mixed languages:** user-facing error strings in the provider and
  `main.py` are in Spanish while the rest of the code is English. Decide if
  that is deliberate (user-facing text) or leftover.

## 3. Computation: metrics/context.py and the 6 metrics [OPEN]

## 4. Narration: llm.py, narration registry, the 5 narrators [OPEN]

## 5. Output: main.py, types.py, runs_log, frontend [OPEN]

## 6. Periphery: scripts, tests, CI, Dockerfile, docs [OPEN]

## 7. Open issues vs. reality [OPEN]

Group the open GitHub issues by topic; mark which become unnecessary, shrink or
merge if the cuts from stages 2–6 go ahead.

## Cut candidates

Filled in as each stage closes. Format: candidate — gain — loss/risk — decision.
