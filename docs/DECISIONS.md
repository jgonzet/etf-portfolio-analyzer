# Technical Decisions

This log records the non-obvious technical and product decisions behind the
project: what was chosen, what was rejected, and why. It is maintained going
forward by `/close-feature`, and was seeded retroactively by extracting the real
decisions already described in the narrative of `docs/PROGRESS.md` — each entry
cites the `PROGRESS.md` date it came from rather than repeating the full story.
Most recent decision first.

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
**Reasoning:** Keep the tunable risk criterion in code where it's visible and testable; scope the LLM to qualitative direction only. Fuller deterministic/LLM split — not asking the model to rank or check the threshold at all — is documented direction on the `llm/prompt-and-agents` branch, not yet done: the current prompt still asks the model to flag the threshold.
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
