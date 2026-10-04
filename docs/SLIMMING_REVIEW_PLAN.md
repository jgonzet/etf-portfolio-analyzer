# Slimming review plan

Walkthrough of the app as it is today plus the open issues, looking for
redundancy and over-engineering. Goal: a simpler app without losing
robustness. Tracked by #31.

How to read this file:
- The walkthrough (stages 1–7) is finished. A stage tagged `[OPEN]` means its
  cut candidates are still undecided, not that its reading is pending.
- Each stage lists **cut candidates** (letters A–R: what is gained, what is
  lost, and a `Decision:` line; a decided one is tagged `[DONE]` or `[KEPT]`
  in its title) and **things to verify** (claims not yet confirmed; each says
  what was and wasn't checked).
- The last section, "Outcome", records how the review ended and where each
  finding went.
- Dates: stages 1–4 were read on 2026-10-01, stages 5–7 on 2026-10-02.
- The last section suggests an order for continuing.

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
- The frontend renders little of what the backend computes (#16). Answered in
  stage 5: it reads only `sectors`.

## 2. Data input: parser, market_data_provider, cache, market_data [RESOLVED]

Layers: `context.py` → `market_data.py` → `cache.py` (disk) and
`market_data_provider.py` (yfinance). Read in full on 2026-10-01.

### Cut candidates
- **[DONE] A. One generic helper for cache → fetch → stale fallback → set.**
  `market_data.py` repeats that pattern five times (profile, holdings, asset
  classes, equity holdings, fund operations). Gain: roughly 100 lines, and #29
  (report stale cache served) becomes a change in one place instead of five.
  Risk: low, `tests/test_market_data.py` pins the behavior. Decision: DONE
  2026-10-03 (commit `ece74ca`). Correction: those tests covered only two of
  the five getters, so tests for the other three were added first. Applied to
  the four identical getters; `get_company_profile` was left out on purpose
  (it differs, see #30). Verified by comparing old and new output on real
  runs (see PROGRESS 2026-10-03).
- **B. [RETRACTED 2026-10-02] Parser `isnull()` check.** The first version of
  this plan claimed the check could never fire because `.astype(str)` turns an
  empty value into the text `"nan"`. That is wrong for this project's pandas
  (3.0.2, `pyproject.toml`): there `astype(str)` keeps the missing value, the
  check fires and a blank ticker gets a 400 (verified by running it). It would
  only be dead on pandas 2. Keep it. Replaced by the verified parser gaps below.

### Keep (worth recording why)
- `not_found` vs `fetch_error` classifier: real value, found by a real failure.
- Atomic cache write and the `CacheBackend` Protocol: 8 lines, cheap.

### Things to verify before concluding anything
- **Network round trips.** `asset_classes`, `equity_holdings` and
  `fund_operations` each build a new `yf.Ticker` per ETF: possibly 3 fetches
  where 1 would do. Performance, not simplicity; measure before proposing.
  Not measured.
- **Cache write cost.** Every `set` rewrites the whole JSON file. On a cold
  start with many symbols, `company_profiles.json` is rewritten once per
  symbol. Not measured.
- **`get_company_profile` differs from the other four** (no stale-copy warning,
  returns `Unknown`/`None` instead of re-raising). Accidental or intentional?
  Overlaps with #30. Not checked beyond reading the code.
- **`fetch_etf_holdings` reads `etf.info` outside the `try`** (line 56; a second
  access happens only if the first price is missing). A failure there bypasses
  `_classify_fund_data_error` and surfaces as a raw exception. And if neither
  `regularMarketPrice` nor `previousClose` exists, `etf_price` would be `None`
  although typed as `float`. Neither case checked.
- **`fetch_equity_holdings` does `1 / float(...)`** outside the `try`.
  VERIFIED 2026-10-03 with a fake yfinance frame, now for P/E only (candidate
  C removed the other three ratios): P/E `0.0` raises `ZeroDivisionError` and
  P/E `<NA>` raises `TypeError`, in both cases `_fetch_by_etf` drops the ETF
  with no log and no field in the response; P/E `NaN` is kept, flows into
  `portfolio_weighted.pe` and makes the whole `/analyze` response fail at
  serialization (Starlette rejects NaN in JSON). None of the three occurs in
  the local 15-ETF portfolio. This is the real-world version of the same
  silent drop that hid EWI and EWS before C (they had `Price/Cashflow = 0.0`).
  What to do with a degraded ETF is the decision of #29, so it was not
  patched here.
- **Parser gaps, VERIFIED 2026-10-02 by running `parse_portfolio`:**
  - empty file → `EmptyDataError` (not an `HTTPException`): a 500, not a 400.
  - binary / non-UTF-8 file → `UnicodeDecodeError`: same, a 500.
  - header only → `[]`; `/analyze` then answers 502 "no holdings for any
    ETF", which is a misleading message for an empty upload.
  - blank `quantity` → accepted as `NaN`. It would flow through every
    calculation and, most likely, fail at the end when the response is
    serialized (Starlette refuses NaN in JSON): a 500. Not tested end to end.
  - negative or zero `quantity` → accepted as is.
  - duplicated ticker → accepted (and handled downstream, see PROGRESS
    2026-09-15, now in `PROGRESS_ARCHIVE.md`).
  - blank ticker → correctly rejected with 400.
  Which of these deserve a clean 400 is a small decision for later.
- **Cache config is read at import time** and `if CACHE_ENABLED` appears 15
  times in `market_data.py` (three per getter). Goes away with candidate A, if taken.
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

## 3. Computation: metrics/context.py and the 6 metrics [RESOLVED]

Read in full on 2026-10-01: `registry.py`, `__init__.py`, `context.py` and the
six metrics. Overall the metrics are small, readable, one file each, and
isolated from each other. Most of the weight is data computed for later use.

### Cut candidates
- **[DONE] C. Trim `valuation` to P/E only.** `pb`/`ps`/`pcf`, `spread` and
  `by_etf` are fetched, cached, typed, computed and tested, then the
  valuation prompt explicitly tells the LLM to ignore them
  (`narration/valuation.py:61`). Nothing in `app/` reads them besides
  `valuation.py` itself; they only appear in the response and in tests.
  Estimated gain (not measured): smaller `fetch_equity_holdings`, about 60
  lines in `valuation.py`, types, tests. Cost: reverses the 2026-09-17 decision
  to keep them "in case"; needs a new DECISIONS entry. Open question: will #16
  (the frontend rebuild) want them? Decision: DONE 2026-10-03 (commit
  `fa43d23`; new DECISIONS entry). The user said #16 will not show them.
  Not removed: `portfolio_weighted.pe` (the prompt reads it), so `by_etf`
  went but the per-ETF computation stays inside the metric. Found on the way:
  `Price/Cashflow = 0.0` made two ETFs of the local portfolio drop out of
  valuation silently (see PROGRESS 2026-10-03). The stale
  "pb/ps/pcf" line at the end of the valuation prompt was removed afterwards
  (commit `1e5d67c`). Left for later: the `docs/INSIGHTS.md` §5 text (candidate
  O).
- **[DONE] D. `expense_ratio` is not narrated** ("kept for the dashboard table").
  It costs a full metric, a fetch per ETF, a cache file, a provider function,
  types and a test file. Stage 5 answered the question this depended on:
  nothing consumes it today. What remains is a product call: will #16 show
  the annual cost? Decision: DONE 2026-10-03 (commit `2a1983d`; new
  DECISIONS entry). The user said no. Removed together with its fetch, cache
  file, types, tests and README mentions; real output verified identical
  apart from the removed key.
- **[DONE] E. `ctx["portfolio"]` is stored but never read** by any metric or by
  `main.py` (grep of `app/` for `ctx["portfolio"]`). Remove the field from
  `MetricContext` and `build_context`. Note: three test files build a context
  with that key (`test_metrics_sector_exposure.py`, `test_metrics_expense_ratio.py`,
  `test_metrics_registry.py`) and `test_metrics_context.py:322` asserts it, so
  those tests change too. Decision: DONE 2026-10-03 (commit `4d56a9b`).
  Re-checked that nothing reads it (the `"portfolio"` key in
  `asset_class.py` is that metric's own result, not the context); real
  output identical before and after.
- **[DONE] F. Two copies of the small "fair-share level" helper** (only the helper,
  not the metrics: `sector_exposure` measures concentration by sector and
  `concentration` by company, and they stay separate).
  `sector_exposure._concentration_level` and `concentration._overweight_level`
  do the same ratio-to-label step with different thresholds. One helper taking
  the thresholds. Small gain. Related: sector thresholds are named constants
  but concentration's `2`/`3` are inline literals, which works against #15
  (tuning the multipliers). Decision: DONE 2026-10-03 (commit `bdf22a1`).
  One `overweight_level(exposure, fair_share, moderate, high)` in the new
  `app/metrics/levels.py` (nothing existing fit: `context.py` is data input);
  concentration's 2/3 are now `HOLDING_*_MULTIPLIER` constants. The net line
  count is about the same; the gain is one definition and named thresholds
  for #15. Verified old vs new on a 96-case boundary grid and on real output.

### Smaller repetitions (low priority, may not be worth abstracting)
- "iterate `etf_usd_exposure`, read this ETF's raw data from `ctx`, skip if
  missing, raise `ValueError` if none, weighted average by USD" appears three
  times (`asset_class`, `valuation`, `expense_ratio`).
- The `... if total else 0.0` guard appears 14 times across the metrics.
- `exposure_pct_by_etf` is computed identically in `sector_exposure` and
  `overlap`.

### Things to verify before concluding anything
- **`cast(dict, e)[field]`** (6 times, in `asset_class` and `valuation`) is a
  workaround for indexing TypedDicts by a string. It suggests the typed shape
  is fighting the code there. Does a simpler structure remove the casts?
- **Metrics return plain `dict`** (`MetricFn = Callable[[MetricContext], dict]`)
  and `main.py` ends with `cast(AnalyzeResponse, ...)`. So the TypedDicts of
  each metric's output are not checked where they are merged. See stage 5.
- **Naming mismatch:** the sector metric registers as `"sectors"` while its
  narrator registers as `"sector_exposure"`. `metrics_status` keys and
  `narration` keys therefore don't line up.
- **Early rounding:** every metric rounds to 2 decimals while computing, and
  some later sum the rounded values (e.g. `concentration` `rest_total`,
  `asset_class` `total_usd`). Probably a negligible drift; confirm it can't
  show up as a percentage not adding to 100.
- **`concentration` returns every holding** plus a `top_holdings_chart` that
  repeats the top 20. Today only the narrator reads the full list (stage 4);
  the frontend reads nothing from it.
- **`metrics_status.reason` exposes `str(e)`** of any exception, which
  contradicts the narration rule of never putting exception text in the
  response. Same family as the 502 detail. (stage 5)
- **ETF with empty holdings** is left out of `etf_usd_exposure` and therefore
  out of three metrics (known gap; according to PROGRESS 2026-09-15 a test
  pins the current behavior, not re-checked now). Related to #29.
- **User-facing `ValueError` messages in Spanish** (`asset_class`, `valuation`,
  `expense_ratio`) end up in `metrics_status.reason`. Same language question
  as in stage 2.
- **Stale reference:** `valuation.py` and `sector_exposure.py` cite
  `docs/insights.md` (lowercase); the file is `docs/INSIGHTS.md`.

## 4. Narration: llm.py, narration registry, the 5 narrators [RESOLVED]

Read in full on 2026-10-01: `llm.py`, `narration/__init__.py`, `registry.py`
and the five narrators. Each narrator is 55–90 lines, of which most is
prompt text; the Python around the prompt is small. The weight here is the
shape (registry + fixed convention) more than the code.

Rule to keep in mind: the user's global CLAUDE.md ("Working with LLMs") says a
prompt that already works is not replaced without agreeing first how to tell
whether the new version is better. So anything below that changes prompt text
or what goes into it is parked for the per-insight refinement issues (#18,
#19, #20, #23, #25), not done as slimming.

### Cut candidates
- **[KEPT] G. The `narrate()` boilerplate.** All five have the same shape: "if the
  data this insight needs is missing, return `NO_DATA_ANALYSIS`, otherwise
  `generate_narration(build_prompt(enriched))`". The condition for "missing"
  differs per insight (a missing key, an empty list, a nested field), so the
  registry would need a per-insight check passed in next to `build_prompt`.
  Small gain (~25 lines) and it changes a convention decided on 2026-09-27;
  Decision: KEPT AS IS 2026-10-03 (the user agreed: the saving is small and
  it would change a convention).
- **[KEPT] H. Merging the two registries** (`metrics/registry.py` and
  `narration/registry.py`, same decorator + dict + `pkgutil` loop) into one
  generic piece. Gain roughly 40 lines. Leaning towards leaving them: the two
  are small, and merging couples two layers on purpose kept apart.
  Decision: KEPT AS IS 2026-10-03 (the user agreed: merging would couple two
  layers kept apart on purpose).
- **[DONE] I. Stop sending `prompt` in the HTTP response.** Each narration carried
  its exact prompt (the `concentration` one is ~27 KB), so the browser
  received all five prompts, which contain the portfolio. Only the runs log and
  the preview script need them. Keep the field in the log and drop it from the
  response. Reversed part of the decision of 2026-10-01 ("available to any
  consumer"); also related to #26 (privacy).
  Decision: DONE 2026-10-02 (commit b838dcb; note added to DECISIONS.md).
  Verified first that the runs log reads the prompt from memory, not from
  the HTTP response.

### Parked for the prompt refinement issues (not slimming)
- **`concentration` sends every holding to the LLM**, while its own
  instructions say "don't list them one by one, 1–2 examples at most". Sending
  only the moderate/high ones plus a top-N would shrink the prompt and
  probably help the answer. It changes the prompt input, so it goes with #20
  (after #32).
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
  prompt=10255 keep=5 new=4096`. The model sees about 40% of that prompt and
  nothing reports it. Out of scope for this slimming review: handled in #32,
  and it affects how far #20 and #21 can be trusted.
- **Sequential calls, 30 s timeout each, constant timeout.** Worst case is
  5 × 30 s = 150 s with the HTTP request open the whole time; a cold model can
  already exceed 30 s on the first call and turn that insight into `llm_error`.
  The timeout is a constant (`OLLAMA_TIMEOUT_SECONDS`) while model and host are
  env vars. All of this is now tracked in #33.
- **`docs/INSIGHTS.md` is 799 lines and holds a "draft prompt" per insight**
  that now also exists in code (`narration/*.py`). Two copies of the same
  prompt can drift. The drafts were NOT compared with the code. See
  candidate O.
- **The default path `data/captures/runs.jsonl` doesn't exist yet** on this
  machine (checked 2026-10-02): the smoke test writes to a temporary file on
  purpose, and no real run has used the default path. Informational; the
  smoke test does exercise the log writing end to end.
- **`enriched: dict` and `NarratorFn = Callable[[dict], ...]`** are untyped
  at the same boundary seen in stage 3 (metrics return `dict`). See stage 5.

## 5. Output: main.py, types.py, runs_log, frontend [RESOLVED]

Read in full on 2026-10-02: `main.py`, `types.py`, `runs_log.py`,
`static/app.js` and `static/index.html`.

### Known and accepted: the current UI is stale (no action)
The frontend is a placeholder that will be rebuilt from scratch (#16), so this
is not to be fixed or raised again. Kept here only because it explains why the
UI consumes almost nothing.
- `app.js:186` calls `renderAnalysis(data.analysis)`, but the 2026-09-26
  narration rebuild replaced `analysis` with `narration` in the response
  (commit `659957b`); `app.js` was last touched on 2026-08-31. `analysis` is
  `undefined`, so `renderAnalysis` throws on `analysis.available`, the `catch`
  shows "No se pudo contactar la API: ..." and `results.hidden` is never
  cleared. Found by reading the code; not reproduced in a browser.

### What the frontend actually consumes
- Only `sectors` (sector, percent, total_exposure, keys of exposure_by_etf)
  and the (stale) analysis. Nothing else in the response is read by any
  consumer except the narrators. So every field outside `sectors` is, today,
  computed for #16 and for narration only. This is why candidates C
  (valuation extras) and D (`expense_ratio`) can't be judged by "does the UI
  use it": the UI uses nothing yet.

### Cut candidates
- **[DONE] J. Simplify the runs log.** `runs_log.py` is 134 lines (+215 of tests) and
  makes three git calls per request to store `commit`, `dirty`, `diff` and
  `untracked`. The exact prompt is already in each line, so `diff` and
  `untracked` mostly tell us how the prompt was built, which the prompt text
  already says; they matter only for non-prompt code changes (e.g. metrics).
  Keeping `commit` + `dirty` and dropping `diff`/`untracked` would remove
  roughly 35 lines and two fields on `GitState`, and would supersede the
  untracked-files decision of 2026-10-01. Cost: a dirty run could no longer be
  reproduced exactly. Leaning towards keeping it as is unless it hurts; it was
  built recently for a stated purpose. Decision: DONE 2026-10-03 (commit
  `c03ac84`; new DECISIONS entry that supersedes part of the two 2026-10-01 ones).
  Why it existed: to tie each answer to the exact code that produced it while
  prompts are tried without committing each attempt. Cut because the prompt
  text is already stored in each line and the diff could copy secrets from
  tracked files. `dirty` now comes from one `git status --porcelain` call;
  checked identical to the old logic on 11 git situations.
- **[KEPT] K. Duplicate types in `types.py`.** `AssetClassPortfolio` and
  `AssetClassRaw` have identical fields; so do `ValuationWeighted` and
  `EquityHoldingsRaw`. Small. Also, about 70 lines of `types.py` (estimate)
  belong to what C and D would remove (`Valuation*`, `ExpenseRatio*`,
  `FundOperationsRaw`, pb/ps/pcf). Decision: KEPT AS IS 2026-10-03, no code change. After C and D the
  `Valuation*` spread types, pb/ps/pcf and `ValuationByETF` are gone, and so are the
  `ExpenseRatio*` and `FundOperationsRaw` types (D); what is left is
  `ValuationWeighted` and `EquityHoldingsRaw`, both now `{pe}`. The two
  pairs (`AssetClassRaw`/`AssetClassPortfolio`,
  `EquityHoldingsRaw`/`ValuationWeighted`) have the same fields but different
  roles (one ETF's raw data vs the portfolio's weighted result); merging
  would save about 14 lines and lose that distinction, and they would have to
  be split again as soon as one side gains a field.

### Things to verify before concluding anything
- **`build_context` runs on the event loop** (by reading the code; not
  tested under load). `analyze_portfolio` is `async` and only the narrations
  and `log_run` go through `run_in_threadpool`, but `build_context` (all the
  yfinance calls and the 0.2 s sleeps; minutes on a cold cache) runs directly
  inside it. By construction, while it runs `/health`, the static files and any
  other request wait. The 2026-09-01 decision moved the LLM off the loop for
  exactly this reason; the slower part wasn't moved. Fine for a single local
  user; a real problem for a deploy (#8, #28).
- **Coupled to the item above: the cache is not thread-safe** (by reading the
  code; not tested). The natural fix for `build_context` blocking the loop is
  `run_in_threadpool`, but `JsonFileCache` (module-level singletons in
  `market_data.py`) has no lock: two threads calling `set` at once could lose
  each other's entries, or hit "dictionary changed size during iteration"
  while one is writing the file. Today it is safe only because everything runs
  on one thread. Decide both together, not one by one.
- **The runs log can store a secret.** `diff` is `git diff HEAD`, so a tracked
  file edited with, say, a key pasted while testing is written in plain text to
  `runs.jsonl` (git-ignored, checked, but a plain file). The 2026-10-01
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

## 6. Periphery: scripts, tests, CI, Dockerfile, docs [RESOLVED]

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
  up while refining the prompt by hand. Added as a comment on #32.

### Cut candidates
- **[DONE] L. Fixtures: keep them, and add a realistic-size path next to them.**
  (The first version of this candidate said "drop the fixtures layer"; it was
  corrected after checking their purpose.) Original purpose, from the fixture
  headers and DECISIONS 2026-10-01: (1) a frozen input, so the only thing
  changing between two previews is the prompt and not live yfinance data;
  (2) the rows were **deliberately chosen by hand to exercise each branch of
  the prompt** (e.g. concentration: NVDA/AAPL "high", AMZN "moderate"
  portfolio-wide but "high" in its sector, two "normal" rows for contrast; 5 of
  the 150 real holdings). That second point is test-case design, not an
  accident, and a capture can't replace it. What's missing is the opposite
  case: nothing previews the prompt at the size `/analyze` really sends (see
  #32). So: keep small branch-exercising inputs, and let `preview_narration.py`
  also take a full capture. Also, the user's global CLAUDE.md says fixture data
  must be synthetic or anonymized, and these are trimmed real data (see #24):
  the long-term form of the small inputs is synthetic ones that can be
  committed and exist on a fresh clone. Decision: DONE 2026-10-03
  (commit `6f785cd`, new DECISIONS entry): `preview_narration.py --capture` builds
  the prompt from a full `/analyze` response and prints its length; verified
  that it reproduces the 27,138 characters measured for #32. The synthetic
  replacement of the real-data fixtures and the choice of a toy portfolio for
  the repo were moved to #24 (user's call, 2026-10-03), together with the exact
  commits to rewrite. The fixtures were already git-ignored (`ea421ce`).
- **[DONE] M. PROGRESS.md: archive the old entries, keep the last N.** The file was
  84 KB / 1,001 lines / 23 entries (its first 584 lines alone were about 36k
  tokens; the first read was truncated at the 25k-token cap and needed a second
  read) and the global CLAUDE.md made every session read all of it.
  Decision: DONE 2026-10-02. 18 entries moved verbatim to
  `docs/PROGRESS_ARCHIVE.md`, 5 kept (N = 5, roll-over above 8), pointer under
  `## Next`, verified that the two files rebuild the old one exactly; decision
  recorded in DECISIONS.md. The user then updated the global CLAUDE.md and
  `/close-feature`, so the roll-over is proposed at close-out (note added to
  the DECISIONS entry).
- **[KEPT] N. `docs/Diagrama Arquitectura.dc.html` is stale.** Last changed 2026-08-18.
  It is titled "EN CONSTRUCCIÓN" and describes the app as it was in August:
  `main.py` → `parse_portfolio` → `get_all_holdings` and `get_sector` with an
  in-memory `sector_cache`. It has no mention of metrics, narration, Ollama,
  the registries or the disk cache (checked with Spanish and English terms).
  Decision: KEPT 2026-10-03, file untouched (the user's call, asked right
  before deleting as agreed). It stays as a reference example for the
  up-to-date diagram, which cannot be drawn until the app is closed (the
  design is still moving). Not a pending problem: when that diagram is made,
  it replaces or sits next to this one. The old PROGRESS entries that cite the
  file's path stay valid.
- **O. `docs/INSIGHTS.md`** (799 lines): five "draft prompt" copies of prompts
  that now live in `app/narration/*.py` and can drift. They were not compared
  with the code; compare first. Keep the parts #16 needs (visualization
  direction, data shape) and point to the code for the prompts. Agreed
  2026-10-02; do it after #16 so nothing it still needs is removed.
- **[DONE] P. `capture_analyze.py` reuses `smoke_test.py`'s private helpers**
  (`_post_analyze`, `_wait_for_health`) and repeats its start-server /
  tear-down block (~20 lines). A small shared helper, or one script with a
  flag. Small. Decision: DONE 2026-10-03 (commit `47cc36d`). No new file: the
  helpers became public in `smoke_test.py` (`wait_for_health`, `post_analyze`)
  and the start/stop block is one `running_server()` context manager used by
  both scripts. Each script keeps its own behavior (the smoke test redirects
  the runs log, the capture does not). Verified both scripts on the normal path
  and, with a forced timeout, on the failure path (exit code 1, server stopped,
  port free).
- **[DONE] Q. Issue templates (5 templates of 13 lines, plus `config.yml`)** hard-code
  the `type:` label list that the 2026-09-29 decision says should live only in
  GitHub, and issues are created with `gh`, where the structure is already
  defined in the user's CLAUDE.md. Decision: DONE 2026-10-03, all six
  files removed (a tooling/housekeeping commit, not logged in PROGRESS).
  Checked first: issues are created with `gh`, which ignores templates; the
  five `type:` labels in them matched GitHub, so nothing was drifting yet, but
  they are the file copy of the label list that DECISIONS 2026-09-29 rejects.
  Whether any issue was ever created from the web form cannot be known
  (GitHub doesn't record it). The files stay in git history (`f594d15`).
- **[DONE] R. `.gitignore`: 232 lines, about 100 real rules**, almost all from the
  generic Python template (Django, Celery, Scrapy, Marimo, Streamlit, PyPI...).
  The project's own rules are the last ~10 lines. Trimming gains readability
  only; the template also happens to protect `.env` (line 151). Low priority.
  Decision: DONE 2026-10-03: 232 lines down to 46, keeping the Python
  bytecode, build, test and tool-cache rules, the virtualenv and secrets rules
  (`.env`, `.envrc`, `.pypirc`) and the project's own block. Checked in a
  temporary repo with 47 probe names: the 33 that must stay ignored still are,
  the 14 that must stay visible still are, and the repo's own `git status`
  is unchanged. Dropped on purpose: rules for tools the project does not use
  (none of them is a dependency), e.g. Django, Celery, Scrapy, Marimo,
  Streamlit (including `.streamlit/secrets.toml`), tox/nox, Redis dumps.

### Done in this stage
- **Smoke test now uploads the richer portfolio** (`data/Portfolio Thunderhound
  - Portafolio.csv`, 15 single-country ETFs, ~150 holdings) when it exists on
  the machine, and falls back to `data/sample.csv` otherwise (it is git-ignored,
  so a fresh clone doesn't have it). Request timeout raised from 120 s to 300 s
  because a cold-cache run on ~150 holdings may exceed 120 s (not measured:
  the run was done with a warm cache, 15.8 s). Trade-off: this portfolio has 0%
  overlap (single-country ETFs), while `sample.csv` (VOO + QQQ) is the one that
  actually exercises overlap; the smoke checks don't assert an overlap value, so
  nothing fails, but the overlap path is no longer exercised with real shared
  holdings by this script. Commit d00d0cd.

### What stays
- `ci.yml` (mypy + pytest on push/PR), small and doing its job.
- `smoke_test.py` and `preview_narration.py`: each has a clear purpose.
- Tests: 138 test functions in 14 files (140 test cases), about 1:1 with the
  code. The size follows what we cut: `test_market_data.py` (candidate A),
  `test_metrics_expense_ratio.py` and the valuation spread tests (C, D).

### Things to verify before concluding anything
- **Dockerfile:** 14 lines, no `.dockerignore` (so the whole repo, including
  `data/` and `.cache/`, is sent to the Docker daemon as build context even
  though only `app/` is copied), runs as root, no `HEALTHCHECK`. Tracked in
  #28 (which absorbed #14); not a slimming matter.
- **`pyproject.toml`:** `description = "Add your description here"` is still
  the `uv init` placeholder (relevant to the public repo, see #24 and the
  `prep-public` checklist).
- **Are the issue templates used?** (see Q)
- **Does `ipython` (dev dependency) get used by anyone?** Trivial.

## 7. Open issues vs. reality [RESOLVED]

Read all 27 open issues on 2026-10-02 (bodies, not just titles). By milestone
at that moment: 1 in `phase-2-core` (#32), 13 in `phase-2-refinement`, 13 in
`post-phase-2`. The "Groups" and "Proposals" below describe the state **before**
the changes; "Executed" is the final result.

### Groups
- **Prompt refinement (7):** #18, #19, #20, #23, #25 (one "second refinement
  pass" per insight, same method), #21 (end-to-end validation of the 5) and
  #15 (tune the overweight multipliers; needs varied real portfolios nobody
  has). #32 (truncation) comes first for #20 and #21.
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

### Proposals (made before executing)
- Close, because they are done or are not pending work: #12 (both gaps already
  covered by `tests/test_narration.py` and `tests/test_analyze_endpoint.py`,
  which call the endpoint function directly; the HTTP path is the smoke test's
  job), #11 (placeholder deferred "until a replacement data source is chosen",
  DECISIONS 2026-09-03; the limitation is already in the README), #7 (same, the
  README already says it), #9 ("not needed for the single-user MVP").
- Merge: #13 into #8, #27 into #26, #14 into #28.
- Edit text: #21 (drop latency, now #33), and a prerequisite note on #18, #19,
  #20, #23, #25.
- Keep as they were: #10, #15, #16, #17, #22, #24, #29, #30, #31, #32, #33.

### Executed 2026-10-02 (approved by the user as a whole)
- **Closed:** #12 (completed), #11, #7, #9 (not planned), each with a comment
  saying why.
- **Merged:** #13 into #8 (retitled "Decide where Ollama runs in production
  and how the app reaches it"), #27 into #26 (retitled "...runs log is handled
  in a deployed environment (privacy, growth, persistence)"), #14 into #28
  (its checklist now lives there; references in #28 updated to #8 and #26).
  The absorbed ones were closed as duplicates with a comment pointing to the
  survivor. The original bodies of every touched issue were also saved in the
  session's scratchpad, a temporary folder; GitHub's own edit history of each
  issue should hold them too (not checked).
- **Text edited:** #21 (latency part removed, stale "blocked by #5 and #6"
  removed, now points to #32 and #33); #18, #19, #23, #25 got a "Prerequisite"
  note (agree how to judge a prompt change first); #20 got "Order and
  prerequisites" (after #32, plus the same prerequisite).
- **Correction to the proposal:** #32 blocks only #20 and #21, not all five
  refinement issues. The other four need an agreed way to judge a prompt, not
  #32.
- **Result: 20 open issues** (1 in `phase-2-core`, 12 in
  `phase-2-refinement`, 7 in `post-phase-2`). #8 keeps its `type: infra` label
  although it now reads as a decision; not changed.

### Classification (labels and milestones): decided to leave as is
The feeling that "everything is phase 2 and nothing is a priority" matches the
data: milestones say *when* a thing belongs, not *what to do next*, and the
only signal of order is the `## Next` block. Options considered: (a) re-cut the
milestones by real sequencing ("now / next / later"); (b) add a priority signal
(a third dimension next to `type:` and the milestone, which would reopen the
2026-09-29 decision); (c) keep both as they are. **Decision (2026-10-02): (c).**
Order is kept by `## Next` and by the dependencies written in the issue bodies,
and the list is kept short by working through it. Revisit only if it gets out
of hand again. No DECISIONS entry: nothing changed. Where the label and
milestone meanings live: in GitHub itself (descriptions), with the rule in the
user's global CLAUDE.md ("Roadmap") and the reasoning in DECISIONS 2026-09-29;
no file in the repo lists the values, on purpose.

## Outcome (2026-10-03): the review is complete

Every cut candidate has a decision (`[DONE]`, `[KEPT]` or retracted): A, B (retracted), C, D, E, F, G, H, I, J, K, L, M, N, P, Q, R. The "things to verify" were triaged as follows:

- **Resolved during the review:** the runs log possibly storing a secret (J), the issue templates (Q), the P/E fetch failure modes (documented in #29), the stale doc references in code and the Spanish backend error messages (commit `2c8895b`, DECISIONS 2026-10-03).
- **Added to existing issues:** #29 (`get_company_profile` differing, ETFs with empty holdings, raw exception text in responses, corrupt cache read as empty, `etf.info` read outside the `try`), #28 (no upload limits), #24 (the `pyproject.toml` placeholder description), #16 (candidate O: the `docs/INSIGHTS.md` clean-up waits for the frontend).
- **New issues:** #34 (event loop blocked by `build_context` and cache not thread-safe), #35 (invalid uploads should get a clear 400), #36 (watch list of low-priority findings, open to new items).
- **Not turned into anything:** `ipython` stays as a dev dependency (the user uses it).

Outside the review: #29 and #30 for a later session, #32 (truncation of the concentration prompt) and #24 (synthetic fixtures and history clean-up). With this, #31 has nothing left to do.
