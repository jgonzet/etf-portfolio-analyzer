# Technical Decisions

Log of real choices between technical or product alternatives, most recent first. Each entry says what was chosen and what was rejected, so a rejected option isn't proposed again. Measurements and narrative live in `docs/PROGRESS.md`, the code or the cited commit. Dates of old `PROGRESS.md` entries cited in `Source` lines may now be in `PROGRESS_ARCHIVE.md`.

Superseded decisions are in [DECISIONS_ARCHIVE.md](DECISIONS_ARCHIVE.md); this file keeps the ones still in force.

## Narrations: code decides what each one says, the model only phrases it
**Date:** 2026-12-01
**Chose:** Each narration module (`app/narration/<insight>.py`) decides in Python which points, companies and labels the narration carries (e.g. `plan_narration`, `select_named_companies`), and the prompt lists only those, already filled in; the model phrases them and adds nothing.
**Rejected:**
- Passing the data plus conditional guidelines ("if there are HIGH sectors…", "name 1-2 companies that explain it") and letting the model decide — in the pre-V0 audit it stated things the data contradicted.
**Source:** #46; commits `de728c7`, `c04d2f1`, `d7e9980`, `527b4da`.

## The narration language is chosen per analysis in the page, and each language has its own prompts
**Date:** 2026-11-30
**Chose:** An ES/EN switch in the page sends `language` with each `/analyze`; every insight has one prompt module per language in `app/narration/prompts/<language>/`, written separately, while the narration module selects the data once for both.
**Rejected:**
- A server-wide language from an environment variable — showing the demo in the other language would need a restart.
- One prompt text that only swaps the "answer in X" line — the user wants each language's instructions written in that language, with nothing shared.
**Source:** #42; commit `cae3fa2`.

## The frontend is one card per insight, with charts drawn in plain HTML/CSS
**Date:** 2026-11-30
**Chose:** `app/static/cards.js` holds one render function per insight in an `INSIGHT_CARDS` list (chart, then narration); `app.js` only runs the form and the request and isolates a failing card. Charts are hand-drawn HTML/CSS, no library.
**Rejected:**
- A fixed HTML section per insight — adding, removing or reordering an insight would touch the page and the script.
- Chart.js from a CDN — an external dependency the page needs to load, for tooltips and polish the cards don't need yet.
- Charts as images rendered in the backend (seaborn) — no hover, and every visual tweak would go through `/analyze` instead of a page reload.
**Source:** #16; commit `f0dc6b0`.

## UI texts live in one frontend dictionary, `app/static/i18n.js`
**Date:** 2026-11-30
**Chose:** Every interface text is a key in `STRINGS.<lang>`; code calls `t("key", params)` and static HTML uses `data-i18n`. Only `es` exists; #42 adds `en` and picks where the language comes from.
**Rejected:**
- The backend sending the UI texts — couples every label to an API change, for texts only the page uses.
- Leaving texts inline in `index.html`, `app.js` and `cards.js` — switching language would mean editing three files per text.
**Source:** #16, #42; commit `f0dc6b0`.
**Refined 2026-11-30:** #42 added `en`; the language comes from an ES/EN switch in the page (see "The narration language is chosen per analysis in the page, and each language has its own prompts").

## The sample portfolio is a 1,000 USD, 16-ETF portfolio that exercises every analysis
**Date:** 2026-11-27
**Chose:** `data/sample.csv` holds about 1,000 USD in 16 ETFs: an S&P 500 ETF, QQQ and 14 single-country ETFs. It is the only sample: the README example, the smoke test's fallback, and what a fresh clone can run.
**Rejected:**
- Keeping VOO + QQQ — it shows overlap and little else (no flagged sectors or companies).
- Only the S&P 500 and single-country ETFs, without QQQ — they share almost no companies, so overlap was 0%.
- A second sample file next to the old one — two samples to keep in step.
**Source:** #41; commit `532b2e3`.

## Real-portfolio fixtures removed from git history, which changed every commit hash
**Date:** 2026-11-27
**Chose:** Rewrite history with `git filter-repo` to drop the four `tests/fixtures/*_narration.py` files (trimmed captures of a real portfolio). Every commit hash changed, because GitHub's signed initial commit lost its signature: a hash from before 2026-11-27 in an old clone or an outside link no longer resolves. Hashes cited in the docs were updated in `d25d0fb`.
**Rejected:**
- Leaving them in history — they show approximate amounts of a real portfolio; the repo had been public for one day, with no forks.
- Describing them as a made-up portfolio — the files and docs say they are real, so the claim wouldn't hold.
**Source:** #24.

## Geographic exposure uses each company's country of domicile from yfinance
**Date:** 2026-11-02
**Chose:** The geographic insight groups holdings by the company's `country` (domicile) from the same `.info` call as the sector, over the top-10 holdings only. The top-10 limit is a documented limitation, not an issue.
**Rejected:**
- The issuer's country breakdown (iShares, etc.) — covers cases like EIRL's 75/12/10, but needs a fragile scraper per issuer and a terms-of-use check.
- A paid ETF-data API — full coverage, but a key in `.env.secrets`, a cost, and a change to the provider layer.
- Listing or revenue country — yfinance doesn't provide it (DCC.L and ICLR are Irish companies listed in London and the US).
**Why:** With yfinance, EIRL's 10 visible holdings are all Irish, so the non-Irish part of the label-vs-real case sits outside the top 10 and can't be shown.
**Source:** #37, #38, #39.

## Each `JsonFileCache` has its own write lock, and `build_context` runs in the threadpool
**Date:** 2026-10-04
**Chose:** `JsonFileCache.set` holds a per-instance `threading.Lock` while it updates the store and rewrites the file; reads take no lock. `/analyze` runs `build_context` with `run_in_threadpool`.
**Rejected:**
- One global lock in `market_data.py` — it would also serialize the yfinance calls, the slow part, and cancel the point of leaving the event loop.
- Leaving `build_context` on the event loop — fine for one local user, but `/health` and every other request wait during a cold run (#8, #28).
- Locking reads too — a single-key dict lookup is atomic, so it only adds waiting.
- De-duplicating concurrent fetches of the same cold ETF — nothing is corrupted, only repeated work; not worth the extra code now.
**Source:** #34; commits `e1321fb`, `b97e21a`.

## An upload with an unusable quantity is rejected with a 400, never corrected
**Date:** 2026-10-04
**Chose:** `parse_portfolio` answers 400, with the reason and the CSV line, to a blank, zero or negative `quantity` and to an empty, binary or header-only file; the upload is never altered to make it pass.
**Rejected:**
- Turning a negative quantity into a positive one — a short position would count as a long one and the response would look normal.
- Accepting a negative quantity as is — the analysis doesn't model short positions, so exposure numbers would be wrong with no sign of it.
- Accepting a blank quantity as `NaN` — it flows through the calculations and fails when the response is serialized.
**Why:** Short positions, if ever wanted, are a separate feature with their own decision.
**Source:** #35; commit `cfda295`.

## A failed sector lookup gets its own sector, `Unavailable`, and neither placeholder counts as a sector
**Date:** 2026-10-04
**Chose:** A failed profile lookup with nothing cached gets sector `"Unavailable"` (never cached) plus a `dataset_omitted` issue for `company_profiles`; `"Unknown"` stays for no sector from the provider. Neither placeholder counts as a sector: level `normal`, no slot in the fair share, still in `sectors`.
**Rejected:**
- One label for both causes plus a flag on the holding — a new field on every holding for a rare case.
- A new issue code or a per-symbol failure count — `dataset_omitted` already says which ETF's data is incomplete.
- Only the label, with no issue — the failure would stay silent in `data_status`, which #29 set out to end.
- Caching `Unavailable` — one transient failure would hide the real sector until the TTL expires.
- Dividing the fair share by the classified total only — it changes the numbers more than the issue needs.
**Source:** #30; commits `7b045b0`, `c3e1105`, `c946da8`; measured effect and the multi-ETF sector rule in `docs/PROGRESS.md` 2026-10-04.

## The concentration narration sends only flagged holdings, and the model's context window is sized to each prompt
**Date:** 2026-10-04
**Chose:** The concentration prompt lists only holdings flagged `ALTA`/`MODERADA` (none flagged: fixed summary, no model call). `generate_narration` always sends `num_ctx`, raised per call up to `OLLAMA_MAX_NUM_CTX`, else `prompt_too_long`.
**Rejected:**
- Top N holdings by exposure — keeps big `normal` rows and can drop small ones flagged in their sector, which is what the insight is about.
- Raising the context without filtering — a ~10k-token prompt for an answer that uses a fraction, and it grows with the portfolio.
- Measuring after the call and retrying on truncation — exact, but a wasted call under a 30 s timeout; kept only as a log warning.
- Asking the model about an empty list — it invented flagged companies, so Python gives that answer.
- Ollama's default context — depends on the machine's VRAM and changes at deploy (#8, #13).
**Source:** #32; commits `cf72bab`, `a5f74ce`, `a200980`; measurements and logic in `docs/PROGRESS.md` 2026-10-04.

## `/analyze` reports degraded data as a `data_status` plus a list of `issues`, always present
**Date:** 2026-10-04
**Chose:** `/analyze` always carries `data_status` (`ok`/`degraded`) and `issues` (empty when `ok`; `excluded_etfs` folded in). Each issue names the `etf` and has a `code`: `etf_excluded` (`reason`: `not_found`, `fetch_error`, `no_holdings`), `dataset_omitted`, `stale_cache` (with `age_days`); `dataset` may be `company_profiles`.
**Rejected:**
- A single status code — several failures can happen in one request and one code would hide all but one.
- Each case in its own place (a `metrics_status` field, a list apart from `excluded_etfs`) — every consumer would need one reader per case.
- Leaving `excluded_etfs` next to `issues` — the same fact in two places drifts, and nothing reads it.
- Dropping the stale-cache case, or excluding an ETF whole on a partial failure — less robust, and robustness beats a smaller diff.
**Why:** Fixing the format first lets the narration (#17) and the new frontend (#16) be built on it; `ok` is stated, not inferred.
**Source:** #29 (findings from #31); spec in `app/types.py`; 502 body, one issue per code/ETF/dataset and generic `metrics_status` reasons in `docs/PROGRESS.md` 2026-10-04.

## Backend error messages are in English; prompts and the model's answers stay in Spanish
**Date:** 2026-10-03
**Chose:** Every message the backend itself produces on failure (HTTP error details, metric `ValueError`s, provider errors, fallback narration `summary`) is in English; prompts and the model's answers stay in Spanish.
**Rejected:**
- Leaving error strings in Spanish, mixed with English elsewhere — the user wants English errors and it clashed with the English code and README.
- Translating the prompts too — their language instructs the model about its answer, it isn't a backend message.
**Why:** The frontend still shows Spanish text; it will be rebuilt (#16) and the UI language is in the watch list (#36).
**Source:** #31 (stages 2 and 3); commit `5601011`.
**Superseded 2026-11-30 (in part):** the prompts and the model's answers are now Spanish or English per request (see "The narration language is chosen per analysis in the page, and each language has its own prompts"); backend error messages are still English.

## The runs log keeps the commit and a dirty flag, not the diff or the untracked file names
**Date:** 2026-10-03
**Chose:** Each run line records `commit` (short hash of HEAD) and `dirty` (tracked changes or non-ignored untracked files), from one `git status --porcelain`. The `diff` and `untracked` fields are gone.
**Rejected:**
- Keeping the diff — the stored prompt covers a prompt-only change, and the diff copies tracked files' text into a plain file (a pasted key would reach `runs.jsonl`).
- A smarter diff that skips sensitive files — it needs a list of what is sensitive, more code than the feature it protects.
**Source:** `docs/SLIMMING_REVIEW_PLAN.md` stage 5 (J); commit `100c071`; supersedes part of the two 2026-10-01 runs-log entries.

## Narration previews run at two sizes: small branch-exercising fixtures and a full capture
**Date:** 2026-10-03
**Chose:** Keep the hand-picked fixtures in `tests/fixtures/` (small, one per prompt branch) and add `--capture path.json` to `scripts/preview_narration.py` to build the prompt from a full `/analyze` response and print its length.
**Rejected:**
- Previewing only on captures — one real portfolio can't be relied on to contain every branch (e.g. "high" portfolio-wide vs "moderate" but "high" in its sector).
- Keeping only the fixtures — they hid the #32 truncation: ~900 tokens in the fixture, ~10k sent by `/analyze`.
**Why:** Replacing the real-data fixtures with synthetic ones is not decided here; it is #24.
**Source:** `docs/SLIMMING_REVIEW_PLAN.md` stage 6 (L); commit `1d4f0c7`; see #24, #32.
**Refined 2026-11-27:** #24 is closed; synthetic fixtures are now #41.

## expense_ratio removed: no consumer, so no metric
**Date:** 2026-10-03
**Chose:** Remove the `expense_ratio` metric and everything that existed only for it (provider call, getter, cache file, context field, types, tests, README mentions); `/analyze` no longer has the key.
**Rejected:**
- Keeping it "for the dashboard table" (2026-09 choice) — never narrated and unused by the current and rebuilt (#16) frontend; it cost a metric, a fetch and a cache file.
**Why:** If a consumer appears, rebuild it from `Annual Report Expense Ratio` in yfinance's `fund_operations`.
**Source:** `docs/SLIMMING_REVIEW_PLAN.md` stage 3 (D); commit `a666b57`.

## Valuation reduced to P/E only: P/B, P/S, P/CF, the per-ETF list and the spread are removed
**Date:** 2026-10-03
**Chose:** `valuation` keeps only P/E (`portfolio_weighted` as `{"pe": ...}`, `pe_distribution`, `pe_extremes`); `pb`/`ps`/`pcf`, `by_etf` and `spread` are removed from the metric, the types and `fetch_equity_holdings`. The obsolete prompt line about them was dropped later (`bb24063`).
**Rejected:**
- Keeping them "in case narration extends to them" (2026-09-17 choice) — nothing read them in two weeks, and re-adding is a small change.
- Removing `portfolio_weighted` too — the prompt reads its P/E, so the model's input would change.
**Why:** Decided once the question was "will the rebuilt frontend (#16) show them?": no.
**Source:** `docs/SLIMMING_REVIEW_PLAN.md` stage 3 (C); commits `2fd6848`, `bb24063`; side effect (weighted P/E 21.39 → 21.14) in `docs/PROGRESS.md` 2026-10-03.

## PROGRESS.md keeps only the most recent entries; older ones move to an archive file
**Date:** 2026-10-02
**Chose:** `docs/PROGRESS.md` keeps `## Next` and the 5 most recent entries; once it has more than 8, the oldest go verbatim to `docs/PROGRESS_ARCHIVE.md`, with a pointer under `## Next`. The archive isn't read at session start.
**Rejected:**
- One file, reading only its tail by rule — it keeps growing and anything that reads it whole pays more each time.
- Deleting or summarizing old entries — the log is the record and entries aren't rewritten.
- One file per entry or per month — more files for the same information.
**Why:** The single file was 84 KB and its first read hit the 25,000-token cap.
**Source:** `docs/SLIMMING_REVIEW_PLAN.md` stage 6 (M); CLAUDE.md and `/close-feature` now define and propose the roll-over (resolved 2026-10-02).

## Every narration run is appended by the app to a JSONL runs log, one line per run
**Date:** 2026-10-01
**Chose:** `POST /analyze` appends one JSON line per request to `RUNS_LOG_PATH` (default `data/captures/runs.jsonl`, git-ignored) via `app/services/runs_log.py::log_run`; `scripts/preview_narration.py` writes to it too. A failed write only logs a warning; a dirty tree is recorded, not refused.
**Rejected:**
- A script-only writer — only test runs would be logged, not real `/analyze` calls.
- One line per pair — it repeats the run metadata in every line.
- One file per run plus an index — more pieces for the same information.
- Refusing to capture on a dirty tree — it blocks trying a prompt without committing first.
- Extra metadata (branch, CSV hash, timing) or persisting the console log — not needed to tie a run to its code.
**Source:** `app/services/runs_log.py`, `app/types.py::RunRecord`; known gaps #26, #27.
**Superseded 2026-10-03 (in part):** the stored `git diff HEAD` was removed; see "The runs log keeps the commit and a dirty flag".

## Narration results carry an error category and the exact prompt; exception detail stays in the log
**Date:** 2026-10-01
**Chose:** `LLMAnalysis` gains `error` (only when `available` is False: `no_data`, `llm_error`, `empty_response`, `narrator_error`) and `prompt`, the exact text sent. `prompt` goes to the runs log and is dropped from the `/analyze` response; exception text goes only to the app log.
**Rejected:**
- Keeping `available` as the only flag — it covered four situations told apart only by free text.
- Putting the exception message in the response — it could expose hosts or paths.
- Rebuilding the prompt with `build_prompt`, or copying it by hand — not guaranteed to equal the text actually sent.
- Passing the insight name into `generate_narration` — it changes a signature every narrator calls.
- Keeping `prompt` in the `/analyze` response (first version) — responses grew several times (~27 KB for `concentration`) and echoed the portfolio back to the browser (#26).
**Source:** `app/services/llm.py`, `app/narration/registry.py`, `app/types.py::LLMAnalysis`; refined 2026-10-02 (prompt out of the response).

## Narration prompts evaluated by hand against frozen real-data fixtures; full /analyze captures kept out of git
**Date:** 2026-10-01
**Chose:** Each narration prompt is checked by hand: a frozen fixture (`tests/fixtures/<insight>_narration.py`, a trimmed slice of a real `/analyze` run) feeds `scripts/preview_narration.py`, which calls the local Ollama and prints prompt and answer. `scripts/capture_analyze.py` saves full responses to the git-ignored `data/captures/`.
**Rejected:**
- Hitting live yfinance on every preview — slow, and a wording change gets confused with a data change.
- Automated assertions on LLM output — no agreed way to score a narration, so pass/fail would be arbitrary.
- Committing the full captures — a bigger exposure of a real portfolio than the trimmed fixtures.
**Why:** The fixtures already in the repo are a known exposure of real portfolio data, tracked as #24.
**Source:** `docs/PROGRESS_ARCHIVE.md` 2026-09-26 (first preview script) and 2026-10-01 (capture script).
**Resolved 2026-11-27:** the real-data fixtures were removed from git history (#24); they stay local only.

## Issues classified on two dimensions — `type:` labels and phase milestones — with the value lists living in GitHub
**Date:** 2026-09-29
**Chose:** Every issue has exactly one `type:` label (kind of work) and one milestone (project phase); values and meanings live in GitHub (`gh label list`, milestones API), the rule in CLAUDE.md's "Roadmap".
**Rejected:**
- Phase as a second set of labels — a phase ends, and milestones show progress, take a date and close; a label would stay forever.
- One hierarchical label for both — GitHub has no label hierarchy, so every type × phase would need its own label.
- Listing labels and meanings in a `.md` file — it would drift the first time a label changes.
**Source:** CLAUDE.md "Roadmap".

## Insight narration rebuilt as an auto-registering package, one sequential Ollama call per insight
**Date:** 2026-09-26
**Chose:** Replace `llm.py`'s hardcoded sector prompt with a generic `services/llm.py::generate_narration(prompt)` and an auto-registering `app/narration/` package (`@register_narrator`, `run_narrations` in `registry.py`, mirroring `app/metrics/`). `AnalyzeResponse.narration` holds one entry per insight; calls are sequential.
**Rejected:**
- One combined prompt for all insights — `docs/INSIGHTS.md` closed each insight with its own draft prompt.
- Concurrent narrator calls from day one — simpler with one narrator, and `NarratorFn` wouldn't change to add them later.
**Why:** Adding an insight is one new file; sequential adds ~30 s worst case per narrated insight, to revisit once multi-insight latency is measured.
**Source:** `docs/INSIGHTS.md` §1; `app/narration/sector_exposure.py`.

## Narration modules follow one fixed internal shape, defined in code rather than restated here
**Date:** 2026-09-27
**Chose:** Every `app/narration/<insight>.py` follows one internal structure, specified in the docstring of `app/narration/__init__.py`, not here; if an insight can't fit it, ask the user first, with the justification.
**Rejected:**
- Free structure per module as long as `build_prompt`/`narrate` exist — `sector_exposure.py` and `overlap.py` converged on one shape by imitation anyway.
- Writing the spec out in this entry — it would drift from the code.
- Pointing at `sector_exposure.py` as the file to copy — the reader couldn't tell the shared shape from what is sector-specific.
**Source:** `app/narration/__init__.py`, `sector_exposure.py`, `overlap.py`.

## Valuation narration scoped to P/E only; company-level P/E distribution and extremes added alongside the existing ETF-level ratios
**Date:** 2026-09-17
**Chose:** Add company-level P/E to `valuation` (`pe_distribution` with median and counts, `pe_extremes` with the top-5 cheapest and priciest), from `fetch_company_profile`. Narration scope: P/E only.
**Rejected:**
- Narrating all four ratios — the same cheap/expensive verdict once per ratio is redundant.
- Dropping `pb`/`ps`/`pcf`/`spread` from the response — kept then, in case narration extended to them.
**Why:** The company-level median resists a few very expensive companies; the gap with the ETF-level weighted P/E is informative.
**Source:** `docs/PROGRESS_ARCHIVE.md` 2026-09-17 (commits `d765102`, `dfe9485`); `docs/INSIGHTS.md` §5.
**Superseded 2026-10-03 (in part):** `pb`/`ps`/`pcf`, `by_etf` and `spread` were removed; see "Valuation reduced to P/E only".

## Asset class rankings replaced by top-5 + rest breakdowns
**Date:** 2026-09-17
**Chose:** Replace `bond_ranking`/`cash_ranking`/`preferred_ranking` with `*_breakdown`: a top-5 by dollar amount plus one aggregated "rest" entry, each with amount and % share.
**Rejected:**
- Keeping the rankings next to the breakdowns — the breakdowns strictly supersede them, so the old fields would be dead data.
**Source:** `docs/PROGRESS_ARCHIVE.md` 2026-09-17 (commit `df06e17`); `docs/INSIGHTS.md` §4.

## Holding concentration rebuilt as a fair-share overweight level, replacing the fixed threshold_pct
**Date:** 2026-09-17
**Chose:** Replace `concentration.threshold_pct` with `portfolio_overweight_level`/`sector_overweight_level`: USD exposure vs fair share (universe total ÷ distinct holdings); under 2x `normal`, 2x–3x `moderate`, 3x+ `high`.
**Rejected:**
- A fixed percentage threshold — it flags a deliberately concentrated small portfolio just for being small, whatever its number of holdings.
**Why:** Relative to fair share it scales from 5 to 500 holdings; reused for sectors (2026-09-18).
**Source:** `docs/PROGRESS_ARCHIVE.md` 2026-09-17 (commit `270b44a`); `docs/INSIGHTS.md` §3.

## Sector concentration rebuilt as a fair-share level; the hardcoded 11-sector reference list lives in sector_exposure.py, not the yfinance-isolation layer
**Date:** 2026-09-18
**Chose:** In `sector_exposure.py`, `concentration_level` replaces `is_concentrated` (fair share over the sectors present; 1.5x/2.0x as named constants), and `missing_sectors` comes from a hardcoded `KNOWN_SECTORS` of yfinance's 11 sector names.
**Rejected:**
- Keeping `is_concentrated` next to `concentration_level` — two overlapping, differently computed signals on one insight.
- `KNOWN_SECTORS` in `market_data_provider.py` — it is insight-specific reference data, like a threshold; the user preferred it next to its use.
- Importing `yfinance.const.SECTOR_INDUSTY_MAPPING` at runtime — an internal detail, not a stable public API.
**Why:** Coverage (sectors ignored entirely) and concentration are distinct signals; a portfolio can look fine by evaluating only what it holds.
**Source:** `docs/PROGRESS_ARCHIVE.md` 2026-09-18, closing `sector_exposure`, the last of the 5 insights.

## Portfolio-wide overlap measured as a headline %, not pairwise ETF comparison
**Date:** 2026-09-18
**Chose:** `overlap.overall_overlap_pct` (% of total USD in companies held by 2+ ETFs) is the one portfolio-level redundancy number, with `overlap_by_etf[].above_portfolio_average` and `SharedHolding.exposure_pct_by_etf` for a per-holding pie.
**Rejected:**
- Pairwise ETF-vs-ETF comparison, or a score built from pairs — it misses overlap spread thin across many ETFs.
- Averaging the per-ETF numbers — "if this ETF were sold" doesn't add up across ETFs; a plain % of dollars in shared companies does.
**Source:** `docs/PROGRESS_ARCHIVE.md` 2026-09-18 (commit `2cbcaae`); `docs/INSIGHTS.md` §2.

## Centralize per-ETF market data fetch in build_context instead of inside each metric's compute()
**Date:** 2026-09-16
**Chose:** `_fetch_by_etf` in `metrics/context.py` prefetches each ETF's data once inside `build_context`; metrics read it from `ctx` (`fund_operations`/`expense_ratio` removed 2026-10-03). `get_all_holdings`/`weight_by_exposure` moved there as private helpers.
**Rejected:**
- Each metric calling its own `get_X` in `compute()` — inconsistent with `sectors`/`concentration`/`overlap`, and fetch orchestration spread over 4 files.
- Merging `services/` and `metrics/` into one folder — the split (external I/O vs computation) is sound; the user asked to evaluate it.
**Source:** architecture evaluation requested by the user, 2026-09-16.

## ETF exclusion reason distinguishes not_found from fetch_error, including a plain HTTP 404
**Date:** 2026-09-14
**Chose:** Typed `ETFNotFoundError`/`ETFFetchError` in `market_data_provider.py`; `_classify_fund_data_error` treats both `YFDataException` and an HTTP 404 as not found, safely when the exception has no `.response`.
**Rejected:**
- Classifying only by `YFDataException` — a nonexistent ticker raises a raw `curl_cffi` `HTTPError`, so it was misclassified as `fetch_error`.
**Why:** A wrong label would silently defeat the split between "doesn't exist" and "couldn't reach yfinance".
**Source:** `docs/PROGRESS_ARCHIVE.md` 2026-09-14.

## etf_usd_exposure computed as quantity × etf_price, not summed from ExposureBySymbol
**Date:** 2026-09-14
**Chose:** Each ETF's real USD exposure is `quantity` × `etf_price`, used to weight the `asset_class`, `valuation` and `expense_ratio` metrics (`expense_ratio` removed 2026-10-03).
**Rejected:**
- Summing `exposure_by_etf` — it only covers yfinance's top-10 holdings per ETF, so every USD-weighted percentage would be quietly wrong.
**Source:** `docs/PROGRESS_ARCHIVE.md` 2026-09-14; caught in plan review.

## Metrics run through a shared context and an auto-registering decorator, not main.py-orchestrated calls
**Date:** 2026-09-14
**Chose:** `app/metrics/` modules register `compute(ctx)` via `@register_metric`, discovered with `pkgutil.iter_modules`. Every metric gets the same per-request `MetricContext`; results merge flat into the response; a metric that raises is isolated and marked unavailable in `metrics_status`.
**Rejected:**
- A hand-maintained import list — it defeats adding a metric without touching a central file.
- Piping each metric's output into the next — none depends on another's output, so it would only couple execution order.
- Nesting results under the registration key — it breaks `overlap`, which needs two sibling top-level keys.
- Letting one metric's exception crash `/analyze` — a broken new metric shouldn't take down `sector_exposure`.
**Source:** `docs/PROGRESS_ARCHIVE.md` 2026-09-14.

## Disk-backed cache behind a swappable backend, lazy refresh, stale-on-error
**Date:** 2026-09-03
**Chose:** One JSON file per cache (`etf_holdings.json`, `sectors.json`) behind a `CacheBackend` Protocol (`get`/`get_stale`/`set`), populated on demand; on a failed refetch of an expired entry, serve the stale value and log a warning.
**Rejected:**
- SQLite / Redis / a containerized DB — premature for a single-user local MVP, and the Protocol keeps the swap cheap.
- A cron cache-warming job — deferred to a multi-user deploy.
- A 502 when a refetch errors — slightly stale data beats a hard failure here.
**Source:** `docs/PROGRESS_ARCHIVE.md` 2026-09-03.

## Isolate the yfinance coupling in a provider module, defer the formal interface
**Date:** 2026-09-03
**Chose:** Every yfinance call lives in `app/services/market_data_provider.py` as plain functions (`fetch_etf_holdings`, `fetch_sector`) returning the project's normalized shapes.
**Rejected:**
- A formal `MarketDataProvider` ABC/Protocol with several implementations, or a richer contract (full holdings) — deferred until a replacement source is chosen.
**Source:** `docs/PROGRESS_ARCHIVE.md` 2026-09-03 (same entry).

## Vanilla static frontend served by the API; blocking LLM call offloaded to a threadpool
**Date:** 2026-09-01
**Chose:** Hand-written `index.html`/`style.css`/`app.js` under `app/static/`, served same-origin by FastAPI (no CORS, no build step); the sync `analyze_with_llm` call wrapped in `await run_in_threadpool(...)`.
**Rejected:**
- An SPA framework with a build pipeline — overkill for a CSV upload and a two-column table.
- An async `llm.py` or Ollama client — it would couple the LLM layer to the event loop for no gain at this scale.
**Source:** `docs/PROGRESS_ARCHIVE.md` 2026-09-01.

## Qualitative analysis via a local Ollama model, always connected externally
**Date:** 2026-08-27
**Chose:** `ollama.Client(host=OLLAMA_HOST, timeout=30)` with `OLLAMA_MODEL`, both env vars read per request; the Dockerfile builds the app only; a broad `except Exception` returns `analysis.available: false` so `/analyze` still answers 200.
**Rejected:**
- A hosted LLM API (OpenAI etc.) — wanted local and free, no per-call cost.
- Bundling the model into the app image — app and model are meant to run on separate machines.
- Letting an LLM failure propagate to the route — the numeric analysis is still useful without the summary.
**Source:** `docs/PROGRESS_ARCHIVE.md` 2026-08-27.

## Concentration threshold as a Python constant; no concrete ticker recommendations
**Date:** 2026-08-27
**Chose:** A `CONCENTRATION_THRESHOLD_PERCENT = 35.0` constant in `llm.py`; the prompt is written not to recommend specific tickers/ETFs.
**Rejected:**
- Recommending concrete rebalancing instruments — it would need a per-sector instrument catalog that doesn't exist.
**Source:** `docs/PROGRESS_ARCHIVE.md` 2026-08-27; see also 2026-09-01.
**Resolved 2026-09-16:** `is_concentrated` is computed in `sector_exposure.py`; the prompt only interprets flagged sectors.
**Superseded 2026-09-18:** the fixed 35% threshold was replaced by `concentration_level`; see "Sector concentration rebuilt as a fair-share level".

## TypedDicts for the pipeline shapes, incremental non-strict mypy
**Date:** 2026-08-21
**Chose:** A `TypedDict` for every dict shape flowing through `/analyze` (`Position` → … → `SectorExposure`) in `app/types.py`; mypy with `ignore_missing_imports = true` and `disallow_untyped_defs = false`.
**Rejected:**
- Dataclasses or Pydantic — the pipeline passes plain dicts (`df.to_dict()`, `{**raw, ...}`), so switching would change the runtime data flow.
- Strict whole-project mypy — too heavy for an MVP.
**Source:** `docs/PROGRESS_ARCHIVE.md` 2026-08-21.

## Test pipeline logic in isolation with mocked providers
**Date:** 2026-08-23
**Chose:** Unit-test the four pipeline functions with hand-built CSVs/dicts, mocking `get_etf_holdings`/`get_sector` via `monkeypatch.setattr`; dollars compared with `pytest.approx`. Extended 2026-09-08 with cache-orchestration tests, still with a mocked provider.
**Rejected:**
- Integration tests against live yfinance, or `/analyze` via `TestClient` — slow, network-dependent, non-deterministic.
**Source:** `docs/PROGRESS_ARCHIVE.md` 2026-08-23; 2026-09-08.
