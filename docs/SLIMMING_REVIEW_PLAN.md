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

Read in full on 2026-10-01: `registry.py`, `__init__.py`, `context.py` and the
six metrics. Overall the metrics are small, readable, one file each, and
isolated from each other. Most of the weight is data computed for later use.

### Cut candidates
- **C. Trim `valuation` to P/E only.** `pb`/`ps`/`pcf`, `spread` and
  `by_etf` are fetched, cached, typed, computed and tested, then the
  valuation prompt explicitly tells the LLM to ignore them
  (`narration/valuation.py:61`). Nothing reads them besides tests and the raw
  response. Gain: smaller `fetch_equity_holdings`, `valuation.py` (~60 lines),
  types, tests. Cost: reverses the 2026-09-17 decision to keep them "in case";
  needs a new DECISIONS entry, and depends on whether #16 (frontend) will want
  them. Decision: pending.
- **D. `expense_ratio` is not narrated** ("kept for the dashboard table").
  It costs a full metric, a fetch per ETF, a cache file, a provider function,
  types and a test file. Keep only if the frontend will show it. Depends on
  stage 5 (does anything consume it?). Decision: pending.
- **E. `ctx["portfolio"]` is stored but never read** by any metric or by
  `main.py` (checked by grep). Remove the field. Decision: pending.
- **F. Two copies of the small "fair-share level" helper** (only the helper,
  not the metrics: `sector_exposure` measures concentration by sector and
  `concentration` by company, and they stay separate).
  `sector_exposure._concentration_level` and `concentration._overweight_level`
  do the same ratio-to-label step with different thresholds. One helper taking
  the thresholds.
  Small gain. Related: sector thresholds are named constants but
  concentration's `2`/`3` are inline literals, which works against #15
  (tuning the multipliers). Decision: pending.

### Smaller repetitions (low priority, may not be worth abstracting)
- "iterate `etf_usd_exposure`, read this ETF's raw data from `ctx`, skip if
  missing, raise `ValueError` if none, weighted average by USD" appears three
  times (`asset_class`, `valuation`, `expense_ratio`).
- `round(x / total * 100 if total else 0.0, 2)` appears about 15 times.
- `exposure_pct_by_etf` is computed identically in `sector_exposure` and
  `overlap`.

### Things to verify before concluding anything
- **`cast(dict, e)[field]`** (6 times, in `asset_class` and `valuation`) is a
  workaround for indexing TypedDicts by a string. It suggests the typed shape
  is fighting the code there. Does a simpler structure remove the casts?
- **Metrics return plain `dict`** (`MetricFn = Callable[[MetricContext], dict]`)
  and `main.py` ends with `cast(AnalyzeResponse, ...)`. So the TypedDicts of
  each metric's output are not checked where they are merged. How much of the
  397 lines of `types.py` is decorative at that boundary? (stage 5)
- **Naming mismatch:** the sector metric registers as `"sectors"` while its
  narrator registers as `"sector_exposure"`. `metrics_status` keys and
  `narration` keys therefore don't line up.
- **Early rounding:** every metric rounds to 2 decimals while computing, and
  some later sum the rounded values (e.g. `concentration` `rest_total`,
  `asset_class` `total_usd`). Probably a negligible drift; confirm it can't
  show up as a percentage not adding to 100.
- **`concentration` returns every holding** plus a `top_holdings_chart` that
  repeats the top 20. Is the full list needed by anyone, or only the narrator
  (whose prompt is ~27 KB)? (stage 4)
- **`metrics_status.reason` exposes `str(e)`** of any exception, which
  contradicts the narration rule of never putting exception text in the
  response. Same family as the 502 detail. (stage 5)
- **ETF with empty holdings** is left out of `etf_usd_exposure` and therefore
  out of three metrics (known gap, pinned by a test, never fixed). Related to
  #29.
- **User-facing `ValueError` messages in Spanish** (`asset_class`, `valuation`,
  `expense_ratio`) end up in `metrics_status.reason`. Same language question
  as in stage 2.
- **Stale reference:** `valuation.py` and `sector_exposure.py` cite
  `docs/insights.md` (lowercase); the file is `docs/INSIGHTS.md`.

## 4. Narration: llm.py, narration registry, the 5 narrators [OPEN]

Read in full on 2026-10-01: `llm.py`, `narration/__init__.py`, `registry.py`
and the five narrators. Each narrator is 55–90 lines, of which most is
prompt text; the Python around the prompt is small. The weight here is the
shape (registry + fixed convention) more than the code.

Rule to keep in mind: CLAUDE.md says a prompt that already works is not
replaced without agreeing first how to tell whether the new version is
better. So anything below that changes prompt text or what goes into it is
parked for the per-insight refinement issues (#18, #19, #20, #23, #25), not
done as slimming.

### Cut candidates
- **G. The `narrate()` boilerplate.** All five are the same three lines:
  "if the data this insight needs is missing, return `NO_DATA_ANALYSIS`,
  otherwise `generate_narration(build_prompt(enriched))`". The registry could
  take `build_prompt` plus a "has data" check and build `narrate` itself.
  Small gain (~25 lines) and it changes a convention decided on 2026-09-27;
  leaning towards leaving it. Decision: pending.
- **H. Merging the two registries** (`metrics/registry.py` and
  `narration/registry.py`, same decorator + dict + `pkgutil` loop) into one
  generic piece. Gain ~40 lines. Leaning towards leaving them: the two are
  small, and merging couples two layers on purpose kept apart. Decision: pending.
- **I. Stop sending `prompt` in the HTTP response.** Today every narration
  carries its exact prompt (the `concentration` one is ~27 KB), so the browser
  receives all five prompts, which contain the portfolio. Only the runs log and
  the preview script need them. Keep the field in the log and drop it from the
  response. Reverses part of the decision of 2026-10-01 made earlier today
  ("available to any consumer"); also related to #26 (privacy).
  Decision: DONE 2026-10-02 (commit b838dcb; note added to DECISIONS.md).
  Verified first that the runs log reads the prompt from memory, not from
  the HTTP response.

### Parked for the prompt refinement issues (not slimming)
- **`concentration` sends every holding to the LLM**, while its own
  instructions say "don't list them one by one, 1–2 examples at most". Sending
  only the moderate/high ones plus a top-N would shrink the prompt and
  probably help the answer. It changes the prompt input, so it goes with #20.
- Boilerplate repeated in prompts and inconsistent between them: "Sos un
  analista financiero", "don't recalculate", "no generic advice about
  consulting an advisor" (present in `sector_exposure` and `concentration`,
  absent in the other three). Also `_LEVEL_LABEL` is defined twice.

### Things to verify before concluding anything
- **[VERIFIED 2026-10-02, tracked separately as #32] Ollama truncates the
  concentration prompt.** Measured with the real `build_prompt` over a captured
  `/analyze` response: concentration is 27,138 chars = 10,255 tokens; the other
  four are 269–1,011 tokens. The app never sets `num_ctx`, Ollama's default
  here is 4096, and its log says `truncating input prompt limit=4096
  prompt=10255 keep=5 new=4096`. The model sees ~40% of that prompt and nothing
  reports it. Out of scope for this slimming review: handled in #32, and it
  affects how far #20 and #21 can be trusted.
- **Sequential calls, 30 s timeout each.** Worst case is 5 × 30 s = 150 s with
  the HTTP request open the whole time; a cold model (first call) can
  already exceed 30 s and turn the first insight into `llm_error` every time.
  The 2026-09-26 decision says revisiting this is "still pending as a to-do,
  not yet filed as an issue": it still has no issue. File one, or decide it is fine?
- **Timeout is a constant** (`OLLAMA_TIMEOUT_SECONDS = 30.0`) while model and
  host are env vars. Intentional?
- **`docs/INSIGHTS.md` is 799 lines and holds a "draft prompt" per insight**
  that now also exists in code (`narration/*.py`). Two copies of the same
  prompt will drift. Check how far they already differ and whether the docs
  should just point at the code. (stage 6)
- **`data/captures/` has no `runs.jsonl` yet** on this machine (only the
  captured Thunderhound response, 84 KB, git-ignored). Not a problem by
  itself, but it means the runs log hasn't been exercised through the real
  app here since it was added; worth one real run before trusting it (#21).
- **`enriched: dict` and `NarratorFn = Callable[[dict], ...]`** are untyped
  at the same boundary seen in stage 3 (metrics return `dict`). Same question
  about how much `types.py` is decorative. (stage 5)

## 5. Output: main.py, types.py, runs_log, frontend [OPEN]

## 6. Periphery: scripts, tests, CI, Dockerfile, docs [OPEN]

## 7. Open issues vs. reality [OPEN]

Group the open GitHub issues by topic; mark which become unnecessary, shrink or
merge if the cuts from stages 2–6 go ahead.

Also review the issue classification itself: nearly everything sits in
`phase-2-core`/`phase-2-refinement` and nothing signals priority. Decide
whether the milestones and `type:` labels still tell us what to do next, and
whether priority needs its own signal (the values live in GitHub; see the
2026-09-29 decision in `docs/DECISIONS.md`).

## Cut candidates

Filled in as each stage closes. Format: candidate — gain — loss/risk — decision.
