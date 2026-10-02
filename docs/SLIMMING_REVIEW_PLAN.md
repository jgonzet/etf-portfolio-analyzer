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
- **B. [RETRACTED 2026-10-02] Parser `isnull()` check.** I claimed it could
  never fire because `.astype(str)` turns an empty value into the text
  `"nan"`. Wrong for this project's pandas (3.0.2, `pyproject.toml`): there
  `astype(str)` keeps the missing value, the check fires and a blank ticker
  gets a 400 (verified by running it). It would only be dead on pandas 2. Keep
  it. Replaced by the verified parser gaps below.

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
- **Parser gaps, VERIFIED 2026-10-02 by running `parse_portfolio`:**
  - empty file → `EmptyDataError` (not an `HTTPException`): a 500, not a 400.
  - binary / non-UTF-8 file → `UnicodeDecodeError`: same, a 500.
  - header only → `[]`; `/analyze` then answers 502 "no holdings for any
    ETF", which is a misleading message for an empty upload.
  - blank `quantity` → accepted as `NaN`. It would flow through every
    calculation and, most likely, fail at the end when the response is
    serialized (Starlette refuses NaN in JSON): a 500. Not tested end to end.
  - negative or zero `quantity` → accepted as is.
  - duplicated ticker → accepted (and handled downstream, see 2026-09-15).
  - blank ticker → correctly rejected with 400.
  Which of these deserve a clean 400 is a small decision for later.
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

Read in full on 2026-10-02: `main.py`, `types.py`, `runs_log.py`,
`static/app.js` and `static/index.html`.

### Known and accepted: the current UI is stale (no action)
The frontend is a placeholder that will be rebuilt from scratch (#16), so this
is not to be fixed or raised again. Kept here only because it explains why the
UI consumes almost nothing.
- **The web UI has been broken since 2026-09-26.** `app.js:186` calls
  `renderAnalysis(data.analysis)`, but the 2026-09-26 narration rebuild
  replaced `analysis` with `narration` in the response (commit `659957b`);
  `app.js` was last touched on 2026-08-31. `analysis` is `undefined`, so
  `renderAnalysis` throws on `analysis.available`, the `catch` shows "No se
  pudo contactar la API: ..." and `results.hidden` is never cleared: the user
  sees an error after every successful analysis. Found by reading the code;
  not reproduced in a browser. #16 describes what the UI doesn't show yet but
  doesn't mention that it fails outright.

### What the frontend actually consumes
- Only `sectors` (sector, percent, total_exposure, keys of exposure_by_etf)
  and the (broken) analysis. Nothing else in the response is read by any
  consumer except the narrators. So every field outside `sectors` is, today,
  computed for #16 and for narration only. This is why candidate D
  (`expense_ratio`) and C (valuation extras) can't be judged by "does the UI
  use it": the UI uses nothing yet.

### Cut candidates
- **J. Simplify the runs log.** `runs_log.py` is 134 lines (+215 of tests) and
  makes three git calls per request to store `commit`, `dirty`, `diff` and
  `untracked`. The exact prompt is already in each line, so `diff` and
  `untracked` mostly tell us how the prompt was built, which the prompt text
  already says; they matter only for non-prompt code changes (e.g. metrics).
  Keeping `commit` + `dirty` and dropping `diff`/`untracked` would remove ~35
  lines, two fields on `GitState`, and the untracked-files decision of
  2026-10-01 would be superseded. Cost: a dirty run could no longer be
  reproduced exactly. Leaning towards keeping it as is unless it hurts; it was
  just built for a stated purpose. Decision: pending.
- **K. Duplicate types in `types.py`.** `AssetClassPortfolio` and
  `AssetClassRaw` have identical fields; so do `ValuationWeighted` and
  `EquityHoldingsRaw`. Small. Also, about 70 lines of `types.py` belong to
  what C and D would remove (`Valuation*`, `ExpenseRatio*`, `FundOperationsRaw`,
  pb/ps/pcf). Decision: pending, follows C/D.

### Things to verify before concluding anything
- **`build_context` runs on the event loop.** `analyze_portfolio` is `async`
  and only the narrations and `log_run` go through `run_in_threadpool`, but
  `build_context` (all the yfinance calls and the 0.2 s sleeps, minutes on a
  cold cache) runs directly inside it. While it runs, `/health`, the static
  files and any other request wait. The 2026-09-01 decision moved the LLM off
  the loop for exactly this reason; the slower part wasn't moved. Fine for a
  single local user; a real problem for a deploy (#8, #13, #28).
- **Coupled to the item above: the cache is not thread-safe.** The natural fix
  for `build_context` blocking the loop is `run_in_threadpool`, but
  `JsonFileCache` (module-level singletons in `market_data.py`) has no lock:
  two threads calling `set` at once can lose each other's entries, or hit
  "dictionary changed size during iteration" while one is writing the file.
  Today it is safe only because everything runs on one thread. Decide both
  together, not one by one.
- **The runs log can store a secret.** `diff` is `git diff HEAD`, so a tracked
  file edited with, say, a key pasted while testing is written in plain text to
  `runs.jsonl` (git-ignored, confirmed, but a plain file). The 2026-10-01
  decision refused to store untracked contents for that same reason; tracked
  diffs carry a smaller version of the same risk. Supports candidate J.
- **No upload limits.** No maximum file size or row count before pandas
  parses the CSV, and each distinct ticker triggers several yfinance calls.
  Probably fine locally; worth deciding before a public deploy.
- **The 502 detail and `metrics_status.reason` expose raw exception text**
  (already noted in stages 1 and 3); this contradicts the rule used for
  narration. Same family as #29.
- **`types.py` output types are documentation, not checks.** Metrics return
  plain `dict` and `main.py` ends in `cast(AnalyzeResponse, ...)`, so
  `OverlapResult`, `ValuationResult` etc. are never verified against what
  is built; they are used as annotations by the narrators and by mypy only
  inside each metric for the inner lists. Still useful as the written spec
  of the response; just not a safety net.
- **Frontend text is Spanish, `<html lang="es">`**, while README and code are
  English. Deliberate (UI) but worth recording.

## 6. Periphery: scripts, tests, CI, Dockerfile, docs [OPEN]

Read on 2026-10-02: the three scripts, `ci.yml`, `Dockerfile`, `pyproject.toml`,
`.gitignore`, the issue templates, the shape of `tests/`, and the structure of
`docs/`.

### Finding that affects #32 (verified by running it)
- **The hand-cut narration fixtures don't produce the prompt production
  sends.** Prompt size built from each fixture vs from the full captured
  response: concentration **2,560 vs 27,138 chars**, sector_exposure 1,982 vs
  2,843; overlap, asset_class and valuation are identical. So the manual
  previews of the concentration prompt (`scripts/preview_narration.py`) ran on
  a ~900-token slice that fits Ollama's 4096 context, while `/analyze` sends the
  ~10k-token one that gets truncated. That is why the truncation never showed
  up while refining the prompt by hand. Worth adding to #32.

### Cut candidates
- **L. Fixtures: NOT removed; add a realistic-size path next to them.**
  (First version of this candidate said "drop the fixtures layer"; the user
  asked for the original purpose and I corrected it after checking.)
  Original purpose, from the fixture headers and DECISIONS 2026-10-01:
  (1) a frozen input, so the only thing changing between two previews is the
  prompt and not live yfinance data; (2) the rows were **deliberately chosen by
  hand to exercise each branch of the prompt** (e.g. concentration: NVDA/AAPL
  "high", AMZN "moderate" portfolio-wide but "high" in its sector, two
  "normal" rows for contrast; 5 of the 150 real holdings). That second point is
  test-case design, not an accident, and a capture can't replace it.
  What's missing is the opposite case: nothing previews the prompt at the size
  `/analyze` really sends (see #32). So: keep small branch-exercising inputs,
  and let `preview_narration.py` also take a full capture. Also, CLAUDE.md
  says fixture data must be synthetic or anonymized, and these are trimmed real
  data (see #24): the long-term form of the small inputs is synthetic ones
  that can be committed and exist on a fresh clone. Decision: agreed in
  direction 2026-10-02; details (synthetic fixtures, preview flag, new
  DECISIONS entry) not done.
- **M. PROGRESS.md: archive the old entries, keep the last N.** The cost: the
  file is 84 KB / 1,001 lines / 23 entries (about 36k tokens just for its first
  584 lines; my first read was truncated at the 25k-token cap and needed a
  second read) and the global CLAUDE.md makes every session read all of it.
  Direction agreed 2026-10-02: do not lose the log. Move the older entries to
  a separate archive file that sessions are not told to read, and leave the
  last N entries (plus `## Next`) in `docs/PROGRESS.md` so a session has the
  recent context. Moving is not rewriting an entry, but the contract lives in
  the user's global CLAUDE.md ("Documentation structure": one chronological
  log) and has to be updated there. Open details: value of N (the last 5
  entries span 2026-09-30 to 2026-10-01), archive file name and location,
  who/what triggers the next roll-over, and whether the "undocumented work
  check" (which reads the last entry's date) keeps working unchanged (it
  should).
  DONE 2026-10-02: 18 entries moved verbatim to `docs/PROGRESS_ARCHIVE.md`,
  5 kept (N = 5, roll-over above 8), pointer under `## Next`, verified that
  the two files rebuild the old one exactly; decision recorded in
  DECISIONS.md. Still pending: update the global CLAUDE.md "Documentation
  structure" and `/close-feature` (user's files, not touched), and the
  roll-over stays manual until then.
- **N. `docs/Diagrama Arquitectura.dc.html` is stale.** Last changed 2026-08-18;
  it has zero mentions of metrics, narration, Ollama or the registry (one of
  "cache"). It describes the app before everything built since. Delete or
  regenerate. Agreed 2026-10-02 in principle; deleting is destructive, so
  ask again right before doing it.
- **O. `docs/INSIGHTS.md`** (799 lines): five "draft prompt" copies of prompts
  that now live in `app/narration/*.py`, which will drift (the concentration
  one already does not match what is sent). Keep the parts #16 needs
  (visualization direction, data shape) and point to the code for the prompts.
  Agreed 2026-10-02; do it after #16 so nothing it still needs is removed.
- **P. `capture_analyze.py` reuses `smoke_test.py`'s private helpers**
  (`_post_analyze`, `_wait_for_health`) and repeats its start-server /
  tear-down block (~20 lines). A small shared helper, or one script with a
  flag. Small. Agreed 2026-10-02, not done.
- **Q. Issue templates (5 files, 66 lines)** hard-code the `type:` label list
  that the 2026-09-29 decision says should live only in GitHub, and issues are
  created with `gh`, where the structure is already defined in CLAUDE.md.
  Probably unused. Agreed 2026-10-02 in principle; verify they are used at all
  before removing.
- **R. `.gitignore`: 232 lines, ~100 real rules**, almost all from the generic
  Python template (Django, Celery, Scrapy, Marimo, Streamlit, PyPI...). The
  project's own rules are the last ~10 lines. Trimming gains readability only;
  the template also happens to protect `.env`. Low priority. Agreed 2026-10-02,
  not done.

### Done in this stage
- **Smoke test now uploads the richer portfolio** (`data/Portfolio Thunderhound
  - Portafolio.csv`, 15 single-country ETFs, ~150 holdings) when it exists on
  the machine, and falls back to `data/sample.csv` otherwise (it is git-ignored,
  so a fresh clone doesn't have it). Request timeout raised from 120 s to 300 s
  because a cold-cache run on ~150 holdings can exceed 120 s. Trade-off to keep
  in mind: this portfolio has 0% overlap (single-country ETFs), while
  `sample.csv` (VOO + QQQ) is the one that actually exercises overlap; the
  smoke checks don't assert an overlap value, so nothing fails, but the overlap
  path is no longer exercised with real shared holdings by this script.

### What stays
- `ci.yml` (mypy + pytest on push/PR), small and doing its job.
- `smoke_test.py` and `preview_narration.py`: each has a clear purpose.
- Tests: 138 test functions in 14 files, about 1:1 with the code. The size
  follows what we cut: `test_market_data.py` (candidate A),
  `test_metrics_expense_ratio.py` and the valuation spread tests (C, D).

### Things to verify before concluding anything
- **Dockerfile:** 14 lines, no `.dockerignore` (so the whole repo, including
  `data/` and `.cache/`, is sent to the Docker daemon as build context even
  though only `app/` is copied), runs as root, no `HEALTHCHECK`. Already
  covered by #14 and #28; not a slimming matter.
- **`pyproject.toml`:** `description = "Add your description here"` is still
  the `uv init` placeholder (relevant to the public repo, see #24 and the
  `prep-public` checklist).
- **Are the issue templates used?** (see Q)
- **Does `ipython` (dev dependency) get used by anyone?** Trivial.

## 7. Open issues vs. reality [RESOLVED]

Read all 27 open issues on 2026-10-02 (bodies, not just titles). By milestone:
1 in `phase-2-core` (#32), 13 in `phase-2-refinement`, 13 in `post-phase-2`.

### Groups
- **Prompt refinement (6):** #18, #19, #20, #23, #25 (one "second refinement
  pass" per insight, same method) and #21 (end-to-end validation of the 5).
  #32 (truncation) comes first for #20 and #21. #15 (tune the overweight
  multipliers) belongs here too and needs varied real portfolios nobody has.
- **Degraded data (3):** #29 (decision), #30 (Unknown sector), #17 (narrate
  excluded ETFs, depends on the format chosen in #29). Candidate A of stage 2
  (one cache helper) makes #29 a one-place change, so A goes first.
- **Deploy and operations (8):** #8 (where Ollama runs), #13 (how the container
  reaches Ollama), #14 (Dockerfile hardening, already a checklist), #26 (runs
  log privacy), #27 (runs log growth/persistence), #28 (containerize everything;
  already references #8, #13, #14, #27), #9 (cache warming), #10 (`?refresh=1`).
  No date for any of this.
- **Product ideas (3):** #7 (suggest concrete tickers), #16 (frontend, to be
  rebuilt), #22 (follow-up chat mechanism).
- **Code health (3):** #11 (formal MarketDataProvider), #12 (test gaps), #24
  (real-portfolio fixtures in git history; tied to stage 6 candidate L).
- **Meta (3):** #31 (this review), #32 (truncation), #33 (latency).

### Proposals (none executed; each needs its own yes)
Close, because they are done or are not pending work:
- **#12**: both gaps are already covered. `tests/test_narration.py` has
  `generate_narration` tests with a fake `ollama.Client` (success, exception,
  empty answer); `tests/test_analyze_endpoint.py` asserts the 502 for "no ETF
  has holdings" and for "building the context fails" (they call the endpoint
  function directly, not through `TestClient`; the full HTTP path is the smoke
  test's job). The issue text predates those tests.
- **#11**: deliberately deferred "until a replacement data source is chosen"
  (DECISIONS 2026-09-03). It describes a placeholder, not work, and the top-10
  limitation is already a known limitation in the README. Per CLAUDE.md, what
  won't be fixed now is a README limitation, not an issue.
- **#7**: same reasoning; the README already says the analysis doesn't suggest
  specific tickers. A product idea with no plan.
- **#9**: "not needed for the current single-user MVP", speculative deploy work.
Merge (fewer issues, same content):
- **#13 into #8**: one decision (where Ollama runs and how the app reaches it).
- **#27 into #26**: one decision (the runs log in a deployed environment).
- **#14 into #28**: #14 is already a 3-item checklist that #28 references.
Edit text:
- **#21**: drop the latency part (now #33); what remains is reading all 5
  narrations over one real portfolio, after #32.
- **#18, #19, #20, #23, #25**: say they come after #32 and need the agreed way
  of judging a prompt (CLAUDE.md: ask before replacing a working prompt).
Keep as they are: #10 (small, real), #15 (low priority), #16, #17, #22, #24,
#26/#8/#28 (as the merged deploy set), #29, #30, #31, #32, #33.
Net effect if all go ahead: 27 open issues become 20.

### Executed 2026-10-02 (approved by the user as a whole)
- **Closed:** #12 (completed), #11, #7, #9 (not planned), each with a comment
  saying why.
- **Merged:** #13 into #8 (retitled "Decide where Ollama runs in production
  and how the app reaches it"), #27 into #26 (retitled "...runs log is handled
  in a deployed environment (privacy, growth, persistence)"), #14 into #28
  (its checklist now lives there; references in #28 updated to #8 and #26).
  The absorbed ones were closed as duplicates with a comment pointing to the
  survivor. Original bodies of every touched issue are saved in the session's
  scratchpad (not in the repo).
- **Text edited:** #21 (latency part removed, stale "blocked by #5 and #6"
  removed, now points to #32 and #33); #18, #19, #23, #25 got a "Prerequisite"
  note (agree how to judge a prompt change first); #20 got "Order and
  prerequisites" (after #32, plus the same prerequisite).
- **Correction to the proposal above:** #32 blocks only #20 and #21, not all
  five refinement issues. The other four need an agreed way to judge a
  prompt, not #32.
- Result: 20 open issues (1 core, 12 refinement, 7 post-phase-2).
- Note: #8 keeps its `type: infra` label although it now reads as a decision;
  not changed.
- **Classification decision (2026-10-02): leave labels and milestones as they
  are.** Order is kept by `## Next` and by the dependencies written in the
  issue bodies; the issue list is kept short by working through it. Revisit
  only if the list gets out of hand again. No DECISIONS entry: nothing changed.

### Classification (labels and milestones)
The feeling that "everything is phase 2 and nothing is a priority" matches the
data: milestones say *when* a thing belongs, not *what to do next*, and the
only signal of order today is the `## Next` block. Options, for the user to
choose: (a) re-cut the milestones by real sequencing (what we work on in the
coming sessions vs. later); (b) add a priority signal (a third dimension next
to `type:` and the milestone, which reopens the 2026-09-29 decision);
(c) keep both as they are and rely on `## Next` plus dependencies written in
the issue bodies. Also pending from stage 6: whether the 5 issue templates are
used at all.

Group the open GitHub issues by topic; mark which become unnecessary, shrink or
merge if the cuts from stages 2–6 go ahead.

Also review the issue classification itself: nearly everything sits in
`phase-2-core`/`phase-2-refinement` and nothing signals priority. Decide
whether the milestones and `type:` labels still tell us what to do next, and
whether priority needs its own signal (the values live in GitHub; see the
2026-09-29 decision in `docs/DECISIONS.md`).

## Cut candidates

Filled in as each stage closes. Format: candidate — gain — loss/risk — decision.
