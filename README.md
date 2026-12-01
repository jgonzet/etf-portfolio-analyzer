# etf-portfolio-analyzer

An ETF says "S&P 500" or "Nasdaq 100" on the label, but what you own is the companies inside it. Hold a few ETFs and the same companies can show up in several of them, and one sector can weigh far more than the labels suggest. This app looks inside each ETF of a portfolio, adds up what you really own, and explains it in plain words.

## Status

MVP, run locally by a single user. You give it a CSV with your ETFs and how many shares of each; it fetches the holdings of every ETF from Yahoo Finance (through `yfinance`) and returns five analyses:

- **Sector exposure**: how much of the portfolio is in each sector, which ones weigh well above an even split, and which sectors are missing altogether.
- **Overlap between ETFs**: how much money sits in companies held by two or more of your ETFs, and how much of each ETF you would still own through the others if you sold it.
- **Holding concentration**: which single companies weigh too much, in the whole portfolio and within their own sector.
- **Asset class split**: stocks, bonds, cash and preferred shares.
- **Valuation profile**: the portfolio's P/E, weighted and median, where the median stands against the global market's P/E, and its cheapest and most expensive companies.

A local LLM (through [Ollama](https://ollama.com)) writes a short narration of each analysis, in Spanish or English. The response also says when the data behind it was incomplete or stale, instead of hiding it.

It is not investment advice, and it does not recommend specific tickers or ETFs: the narrations say which way to move (reduce a sector, diversify), not what to buy.

## Example

`data/sample.csv` is a sample portfolio of about 1,000 USD in 16 ETFs: an S&P 500 ETF (SPYM, 35%), the Nasdaq 100 (QQQ, 10%) and 14 single-country ETFs (Canada, India, Korea, Japan and others). It was run on 2026-11-27 with `llama3.1` on Ollama (RTX 4080 Laptop GPU, 12 GB); the whole request took about 18 seconds with the market data already cached.

What the analyses found:

- **Overlap**: 14.4% of the money is in companies that both SPYM and QQQ hold (Apple, NVIDIA, Microsoft, Amazon, Alphabet, Meta and Tesla). Selling QQQ would leave 35.7% of what it holds still in the portfolio, through SPYM.
- **Sectors**: Technology (33.7% of the covered part) and Financial Services (21.3%) are flagged high. No sector is missing.
- **Companies**: Apple (3.5% of the portfolio), NVIDIA (3.45%) and Microsoft (2.7%) are flagged high, both in the portfolio and within Technology.
- **Asset class**: 99.7% stocks, 0.3% cash, no bonds.
- **Valuation**: weighted P/E of 21.3, median of 18.2 across the 130 companies with a P/E.

The narration of the overlap (this run predates the English option, so the model wrote it in Spanish; translated here):

> 1. The portfolio's overall overlap is 14.44%: that share of the total money is in companies repeated in 2 or more ETFs.
>
> 2. The ETF with overlap above the portfolio average is QQQ, with 35.69% retained if it were sold.

The narrations are not flawless. The one about concentration says (translated):

> On top of that, this overexposure comes with a strong concentration in the Technology sector (21.95% of the portfolio) [...]

21.95% is Apple's share of the Technology sector, not Technology's share of the covered holdings (33.65%). In the same run, the valuation narration calls Tesla the largest weight in the portfolio, when it is 0.94%. The numbers come from Python and are right; the model sometimes puts the wrong label on one of them (see "Known limitations").

## How it works

1. The CSV is read and validated: one row per ETF, with `ticker` and `quantity`.
2. For each ETF, the app fetches its top holdings, the sector and P/E of each of those companies, and the ETF's split by asset class. Every lookup is cached on disk, so a repeated analysis is fast.
3. Each position is converted to dollars (`quantity` × ETF price) and spread over the companies the ETF holds, giving how many dollars the portfolio has in each company, through which ETFs.
4. Five metrics are computed in Python from that shared data. Every comparison and threshold is in the code; the LLM never computes anything.
5. The LLM narrates each metric, one call per analysis. If Ollama is down or a call fails, that narration comes back marked unavailable and the rest of the response is unaffected.

```mermaid
flowchart LR
    CSV["Portfolio CSV"] --> P["Parser"]
    P --> C["Context: holdings, dollars per company"]
    Y["Yahoo Finance (yfinance)"] --> K[("Disk cache")]
    K --> C
    C --> M["5 metrics"]
    M --> N["5 narrations"]
    N -.-> O["Ollama (local LLM)"]
    M --> R["JSON response"]
    N --> R
    C -->|missing or stale data| R
```

Each box is a package of `app/`: `parser/` (CSV validation), `services/` (Yahoo Finance access, the disk cache, the Ollama client and the runs log), `metrics/` (the shared context and one module per metric, discovered automatically), `narration/` (one prompt per metric, also discovered automatically), `types.py` (the shape of every piece of data that moves between them) and `main.py` (the FastAPI app, with the page in `static/`).

## Run

Requires Python 3.12 and [uv](https://docs.astral.sh/uv/). The narrations need [Ollama](https://ollama.com) with the model pulled (`ollama pull llama3.1`); without it the app still answers, with every narration marked unavailable.

```bash
git clone https://github.com/jgonzet/etf-portfolio-analyzer.git
cd etf-portfolio-analyzer
uv sync
uv run uvicorn app.main:app --reload
```

Then send the sample portfolio:

```bash
curl -F file=@data/sample.csv http://localhost:8000/analyze
```

The first analysis of a portfolio has to fetch every company from Yahoo Finance and takes noticeably longer than later ones (not measured; the smoke test allows up to 5 minutes).

A `Dockerfile` builds the app alone, without Ollama. How the container should reach Ollama is not decided yet (#8); on Linux, `docker build -t etf-portfolio-analyzer . && docker run --network host etf-portfolio-analyzer` worked against an Ollama on the host (checked 2026-11-30; the container starts with an empty cache, so the sample took about 3 minutes).

### Configuration

Every setting is an environment variable with a default; none is required.

| Variable | Default | Description |
|---|---|---|
| `OLLAMA_HOST` | `http://localhost:11434` | Ollama server URL. |
| `OLLAMA_MODEL` | `llama3.1` | Model for the narrations. |
| `OLLAMA_NUM_CTX` | `4096` | Context window (in tokens) requested from Ollama. |
| `OLLAMA_MAX_NUM_CTX` | `16384` | Largest context window requested for a prompt that does not fit `OLLAMA_NUM_CTX`; a prompt that does not fit even this is not sent (`prompt_too_long`). |
| `ETF_CACHE_ENABLED` | `1` | `0` bypasses the cache and always hits Yahoo Finance. |
| `ETF_CACHE_DIR` | `.cache` | Directory of the cache files, relative to the working directory. Delete it to clear the cache. |
| `ETF_CACHE_TTL_SECONDS` | `259200` (3 days) | Age at which a cached entry is fetched again. `0` = never expires. |
| `RUNS_LOG_PATH` | `data/captures/runs.jsonl` | Where each analysis is logged (see "Runs log"). Relative to the repository root. |

## Using the app

### The portfolio CSV

Two columns, `ticker` and `quantity`, one row per ETF. Quantities can be fractional. An empty or unreadable file, a missing or repeated column (headers are compared ignoring case and spaces), a blank ticker, or a quantity that is blank, not a number, infinite, zero or negative is rejected with a `400` that says what is wrong (and, for a blank ticker or a bad quantity, on which line): its `detail` carries a `code` and an English `message`, and the web page shows its own text for each code.

### The response

`POST /analyze` takes the CSV as a multipart file (`file`), plus an optional `language` field for the narrations, `es` (default) or `en`, and returns JSON:

| Field | What it holds |
|---|---|
| `sectors`, `missing_sectors` | Sector exposure and the sectors with no exposure. |
| `overlap`, `overlap_by_etf` | Companies held by several ETFs, and the overlap of each ETF. |
| `concentration`, `top_holdings_chart` | Every company with its weight and overweight level, and the data for a top-holdings chart. |
| `asset_class` | Stocks, bonds, cash and preferred shares, for the portfolio and per ETF. |
| `valuation` | Weighted and median P/E, the median against a market reference P/E, the P/E distribution and the extremes. |
| `narration` | One entry per analysis: `available`, `summary` and, when unavailable, an `error` category. |
| `data_status`, `issues` | `ok`, or `degraded` with a list of what went wrong: an ETF that could not be fetched, a dataset that had to be left out, or a stale cached value served because Yahoo Finance failed. |
| `metrics_status` | Whether each metric could be computed. A metric that fails is reported here and the others still answer. |

The exact shape of each field, and the reasoning behind each analysis: `docs/INSIGHTS.md`. If no ETF of the portfolio can be fetched, the answer is a `502` with a `code` and the same `issues` list.

### The web page

`GET /` serves a page to upload the CSV (or type the positions by hand) and shows the result as one card per analysis: its chart, then its narration. Above the cards, a notice lists the `issues` when `data_status` is `degraded`. The charts are plain HTML and CSS, with no chart library:

| Card | Chart |
|---|---|
| Sector exposure | Bars per sector, colored by concentration level; sectors with no exposure listed below. |
| Concentration | The 20 largest companies plus one bar for the rest, colored by overweight level. |
| Asset class | The portfolio's split in one bar, and the non-stock part of each ETF as stacked columns. |
| Overlap | The repeated part of each ETF that has any, and how each shared company splits across ETFs (top 10). |
| Valuation | How many companies fall in each P/E range, and the most expensive and cheapest ones. |

An ES | EN switch at the top changes the page's texts and the language of the next analysis' narrations. Numbers use the English format (`33.71%`, `$1,234`) in both languages, matching how the narrations quote them. The page starts in the language chosen on the last visit or, failing that, the browser's. All interface texts live in `app/static/i18n.js`, one dictionary per language.

A ☀ | ☾ switch next to it toggles a light and a dark theme. Like the language, the page starts in the theme chosen on the last visit or, failing that, the system's.

## Known limitations

- Yahoo Finance only gives the top 10 holdings of each ETF. In the sample, those cover 47% of the money; the rest is invisible to the analysis. Sector percentages are over the covered part; the overlap and each company's weight are over the whole portfolio. A broad ETF (thousands of companies) is mostly outside its top 10, so real overlap can be higher than shown.
- `yfinance` is an unofficial client of Yahoo Finance: lookups can fail or change without notice, and some non-US symbols have no data. Failures are reported in `issues`, never dropped silently.
- Companies with no sector in Yahoo Finance (`Unknown`), or whose lookup failed (`Unavailable`), are listed under those names ("Sin sector" and "No disponible" on the Spanish page) but never flagged as overweight. Some `Unknown` ones are a symbol-format mismatch in Yahoo's holdings lists, e.g. Korean companies listed with the wrong exchange suffix (#43).
- The narrations are written by a small local model. The code decides what each one says and the model only phrases it; on `data/sample.csv`, 10 runs per language came back with no statement the data contradicts, but they read mechanically and have only been checked on that portfolio. The "Example" above predates this change. Refining their style is #18 to #20, #23 and #25.
- The market reference P/E (23, the MSCI ACWI's trailing P/E in July 2026) is a fixed, dated value in `app/metrics/valuation.py`; it goes stale and is updated by hand. The comparison is approximate: the index weights companies by size, the portfolio median does not.
- Switching the language does not rewrite the narrations already on screen: they stay in the language they were requested in, with a notice, until the next analysis.
- The five narrations run one after the other, each call waiting at most 30 seconds. With a cold model or a slow machine the request can take minutes (#33).
- No short positions: a negative quantity is rejected, not modeled.
- Single user, no authentication, meant to run locally.
- Every analysis is appended to the runs log, including the prompts, which contain the portfolio. The file never leaves your machine, but it is never trimmed or rotated either (#26).

## Development

### Tests

```bash
uv run pytest   # unit tests; market data and the LLM are mocked, no network needed
uv run mypy     # type check
```

CI runs both on every push and pull request to `main` (`.github/workflows/ci.yml`).

### Smoke test

`uv run python scripts/smoke_test.py` starts the real app, uploads a portfolio to `/analyze` with real Yahoo Finance and Ollama, checks the shape and a few values of the response, checks that `/health` keeps answering during the analysis, and shuts the app down. It uses `data/sample.csv`.

### Frontend check

`uv run python scripts/frontend_check.py` starts the real app and drives the page in headless Chrome (needs Google Chrome or Chromium installed): it checks the form's validation messages, a rejected upload in both languages, the light/dark and language switches, and a full analysis in English of `data/sample.csv` plus an invalid ticker, which must show five cards and the invalid ticker in the data notice, then switches back to Spanish (sector names included) and sends a rejected upload, which must clear those results. Last, it runs the same analysis in Spanish. The narrations of both full analyses must be in the language requested (checked roughly, by counting common words of each language). Like the smoke test, it hits real Yahoo Finance and Ollama and writes its runs to a temporary log.

### Capturing and previewing

- `uv run python scripts/capture_analyze.py [portfolio.csv]` saves a full `/analyze` response to `data/captures/<name>.json` (git-ignored). The example above comes from one.
- `uv run python scripts/dev_capture.py [capture.json]` copies a capture (default `data/captures/sample.json`) to `app/static/dev/capture.json` (git-ignored); then `/?dev=1` renders it at once, without calling `/analyze`, to adjust the page without waiting for the model.
- `uv run python scripts/preview_narration.py <insight>` builds one narration prompt from a fixture in `tests/fixtures/` and prints the prompt and the model's answer, so a prompt change can be tried without running the whole analysis; `--capture <file>` builds it from a full capture instead, and `--language en` uses the English prompt. The fixtures are a local dev tool, built from a capture of `data/sample.csv` and git-ignored, so a fresh clone has none; `--capture` works without them.
- `uv run python scripts/check_narrations.py [--capture file] [--runs N]` runs the five narrations N times per language (default 10) on a saved capture and flags numbers that are not in the prompt, invented missing sectors and inverted P/E labels; every answer is saved to `data/captures/check_<timestamp>.jsonl`.

### Runs log

Each `/analyze` that reaches the narration step appends one JSON line to `RUNS_LOG_PATH`: timestamp, uploaded file name, git commit (plus whether the tree had uncommitted changes), model, and for each analysis the prompt sent and the answer. It exists to compare prompts and models over time. A failed write is logged as a warning and does not affect the response. The format is documented in `app/types.py` (`RunRecord`, `GitState`, `RunPair`). Inside Docker the image has no git, so the commit is recorded as `null`, and the log is lost with the container unless a volume is mounted (`-v runs:/data -e RUNS_LOG_PATH=/data/runs.jsonl`).

## Documentation

`docs/INSIGHTS.md` describes the data, the narration direction and the charts of each analysis, `docs/PROGRESS.md` logs closed work (older entries in `docs/PROGRESS_ARCHIVE.md`), and `docs/DECISIONS.md` logs technical decisions (superseded ones in `docs/DECISIONS_ARCHIVE.md`). Pending work is tracked as GitHub Issues.

## License

Shown as a portfolio piece. All rights reserved: no license is granted to use, copy or modify the code.
