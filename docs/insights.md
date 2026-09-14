# Insights — Data Layer Spec

This document describes the current state of the MVP's insights: what field
enriches the shared dataset, who consumes it (chart, KPI, or LLM narration),
and what tentative narration direction is being considered for the LLM.

This is not a decision log (that lives in `DECISIONS.md`) — it's the
reference for "how the data layer is shaped today." It gets updated whenever
an insight is added or changed.

**General principle, applies to all 5 insights:** Python calculates
everything exact (metrics, comparisons, thresholds, deltas) and leaves it in
the enriched dataset. The LLM never calculates or decides by fixed rules what
to show — it reads the full enriched dataset and decides, in that call, which
combination of data is relevant to narrate. No subtraction, comparison, or
sum that Python can already resolve is delegated to the LLM.

**Possible consumers for each field:**
- **Narration** → read by the LLM to write the analysis.
- **KPI** → number/table shown directly on the dashboard, no LLM involved.
- **Chart** → feeds a specific frontend visualization.

**Note on "narration direction" sections below:** these are working
hypotheses, not closed decisions. They get finalized insight-by-insight when
we actually write the prompts — at that point other factors we haven't
considered yet (e.g. liquidity, tax implications) may change the framing.
Treat them as a starting point for that conversation, not a spec to implement
as-is.

---

## 1. Sector exposure

*(Pre-existing insight, before this session — documented here for
completeness.)*

**Question it answers:** which industry sectors is the portfolio's money in,
summed across all ETFs?

**Input** (`group_by_sector`, already implemented):

```json
"sectors": [
  {"sector": "Technology", "total_exposure": 1100.00, "percent": 55.0,
   "exposure_by_etf": {"VOO": 815.55, "QQQ": 285.89}},
  {"sector": "Financial Services", "total_exposure": 300.00, "percent": 15.0,
   "exposure_by_etf": {"VOO": 300.00}}
]
```

**Consumers:** Narration (main input of the current prompt) + KPI (sector
table on the dashboard).

**Tentative narration direction:** identify sector(s) above
`CONCENTRATION_THRESHOLD_PERCENT` (currently 35%, constant in `llm.py`); flag
silent overlap between different ETFs sharing a dominant sector; suggest a
diversification direction without recommending specific tickers/ETFs.

---

## 2. Overlap between ETFs

**Question it answers:** of the portfolio's ETFs, which ones are buying
essentially the same underlying companies? And actionably: if I sell one ETF,
how much of that exposure do I still have covered by the others?

**Input — shared holdings** (holding level, internal input + expandable
panel only; filters `ExposureBySymbol` where `len(exposure_by_etf) >= 2`):

```json
"overlap": {
  "shared_holdings": [
    {"symbol": "NVDA", "sector": "Technology", "total_exposure": 730,
     "exposure_by_etf": {"VOO": 300, "QQQ": 280, "SPYM": 150}},
    {"symbol": "MSFT", "sector": "Technology", "total_exposure": 480,
     "exposure_by_etf": {"VOO": 250, "QQQ": 230}}
  ]
}
```

**Input — coverage by ETF** (ETF level, the part that actually gets
narrated; sorted by highest retained coverage first):

```json
"overlap_by_etf": [
  {"etf": "VOO", "retained_if_removed_pct": 54.5, "retained_if_removed_usd": 545},
  {"etf": "SPYM", "retained_if_removed_pct": 50.0, "retained_if_removed_usd": 300},
  {"etf": "QQQ", "retained_if_removed_pct": 41.7, "retained_if_removed_usd": 417}
]
```

**Consumers:** `shared_holdings` → expandable panel only (the user can
explore which specific holdings drive the overlap; **the LLM does not see
this field** — it never reaches the prompt). `overlap_by_etf` → Narration
(the only overlap data that reaches the LLM).

**Tentative narration direction:** the top of `overlap_by_etf` is a candidate
worth calling out for lowest net coverage loss if sold — but this is a
starting hypothesis, not a rule to state as fact. Other factors (liquidity,
tax cost, etc.) aren't modeled yet and may change which ETF is actually the
"best" to drop; this gets refined when the prompt is written for this
insight specifically. When `expense_ratio` (see below) shows a meaningful
cost gap between a highly-overlapping pair, cost may be worth mentioning as
an additional tiebreaker.

**Scalability note:** the calculation is per holding shared across N ETFs at
once (not built from hand-paired combinations), so a holding present in 3+
ETFs isn't double-counted.

**Future extension, out of scope now:** simulating the impact of *adding* a
new ETF before buying it (same calculation engine, run in reverse — "what if
I add this ETF?" instead of "what if I remove this one?"). Requires changing
the input flow (CSV + proposed ETF), not a new insight but a feature on top
of the same calculation.

---

## 3. Holding concentration

**Question it answers:** is there a single company that, summed across all
ETFs, ends up being a disproportionate slice of the portfolio? Different from
sector exposure: a sector groups many companies together, this insight looks
at whether one specific company carries too much weight.

**Input** (same `ExposureBySymbol` as overlap, sorted by `total_exposure`,
with `etf_count` explicit per row):

```json
"concentration": {
  "holdings": [
    {"symbol": "NVDA", "sector": "Technology", "total_exposure": 730,
     "pct_of_portfolio": 36.5, "etf_count": 2,
     "exposure_by_etf": {"VOO": 300, "QQQ": 280}}
  ],
  "threshold_pct": null
}
```

**Input — bar chart** (top 20 + rest, same underlying data, different
consumer):

```json
"top_holdings_chart": {
  "top": [
    {"symbol": "NVDA", "sector": "Technology", "total_exposure": 730, "pct_of_portfolio": 36.5}
  ],
  "rest": {"total_exposure": 145, "pct_of_portfolio": 7.25, "count": 34}
}
```

**Consumers:** `concentration.holdings` → Narration. `top_holdings_chart` →
Chart (vertical bars, top 20 + one final bar grouping the rest).

**Tentative narration direction:** prioritize narrating holdings that
combine high concentration **with** low `etf_count` — those are actionable
via a single sale ("sell X, it's the root of your overexposure"). High
concentration with high `etf_count` is treated as a structural market
pattern rather than something a single sale fixes — or left out of the
narration if it doesn't add actionable value. Don't sort by
`pct_of_portfolio` alone: the combination with `etf_count` is what should
drive what gets mentioned. Same caveat as insight 2: to be finalized
insight-by-insight when the actual prompt is written.

**Open pending items:**
- `threshold_pct` — tentative value, not yet defined; may be dropped
  entirely if it doesn't prove useful in real use.
- **Distribution histogram** ("how many companies fall into each % of
  portfolio coverage" bucket, with sufficiently fine bins) — noted as a
  possible richer visualization of this same insight, beyond a simple
  top-N list. Not designed yet: no bin resolution, no shape decided. Only
  the underlying data (`concentration.holdings`) matters at this stage; the
  histogram itself is deferred to when we design the actual visualizations.

---

## 4. Asset class split

**Question it answers:** of the money invested, how much is actually equity
(stock) versus something else (bond, cash, preferred)? A portfolio with
several stock ETFs can look diversified while having zero real defensive
cushion.

**Input** (yfinance's `asset_classes` per ETF, aggregated at portfolio level
weighted by `usd_exposure`; three independent rankings by dollar amount, not
by %):

```json
"asset_class": {
  "portfolio": {"stock_pct": 98.0, "bond_pct": 1.5, "cash_pct": 0.4, "preferred_pct": 0.1},
  "by_etf": [
    {"etf": "SPYM", "usd_exposure": 300, "stock_pct": 85, "bond_pct": 10, "cash_pct": 4, "preferred_pct": 1,
     "bond_usd": 30, "cash_usd": 12, "preferred_usd": 3},
    {"etf": "VOO", "usd_exposure": 1000, "stock_pct": 99.9, "bond_pct": 0, "cash_pct": 0.1, "preferred_pct": 0,
     "bond_usd": 0, "cash_usd": 1, "preferred_usd": 0}
  ],
  "bond_ranking": ["SPYM", "VOO", "QQQ"],
  "cash_ranking": ["SPYM", "VOO", "QQQ"],
  "preferred_ranking": ["SPYM", "VOO", "QQQ"]
}
```

yfinance's `convertible`/`other` are left out as marginal, unless a future
case shows otherwise.

**Consumers:** `portfolio` → KPI (dashboard summary). `by_etf` + the three
rankings → Narration.

**Tentative narration direction:** bond, cash, and preferred are evaluated as
**three separate categories**, never combined into a single "non-stock"
ranking — mixing them hides that they're different risks (cash is idle money
with no market risk; bond carries its own rate/credit risk; preferred is a
hybrid). For each category, flag the ETF contributing the most in dollars
(not %) — a small ETF with a high % can contribute less real money than a
large one with a low %. No hard Python threshold: the LLM decides if the
magnitude is worth mentioning, including preferred (which may not be worth
naming if marginal).

**Open pending item:** validate against more real portfolios before trusting
the stability of these yfinance fields for country/region ETFs — one tested
case (a country/region ETF) confirmed the expected pattern (`stockPosition`
~96%, `bondPosition` 0%, some `cashPosition`), but this isn't validated at
volume.

---

## 5. Valuation profile

**Question it answers:** is the portfolio paying a premium for what it holds
(growth) or trading cheap relative to what the underlying companies generate
(value)? And specifically: is any ETF in the portfolio an outlier in
valuation style compared to the rest?

**Input** (yfinance's `equity_holdings` per ETF — P/E, P/B, P/S, P/CF already
come inverted as earnings yield, confirmed against real `trailingPE`;
`Median Market Cap` and `3 Year Earnings Growth` dropped, came back `<NA>` on
the ETFs tested):

```json
"valuation": {
  "by_etf": [
    {"etf": "VOO", "pe": 25.16, "pb": 5.20, "ps": 3.65, "pcf": 19.22, "usd_exposure": 1000},
    {"etf": "QQQ", "pe": 29.21, "pb": 8.61, "ps": 6.20, "pcf": 22.94, "usd_exposure": 700}
  ],
  "portfolio_weighted": {"pe": 26.65, "pb": 6.61, "ps": 4.72, "pcf": 20.79},
  "spread": {
    "pe": {"min": {"etf": "VOO", "value": 25.16}, "max": {"etf": "QQQ", "value": 29.21}, "delta": 4.05},
    "pb": {"min": {"etf": "VOO", "value": 5.20}, "max": {"etf": "QQQ", "value": 8.61}, "delta": 3.41},
    "ps": {"min": {"etf": "VOO", "value": 3.65}, "max": {"etf": "QQQ", "value": 6.20}, "delta": 2.55},
    "pcf": {"min": {"etf": "VOO", "value": 19.22}, "max": {"etf": "QQQ", "value": 22.94}, "delta": 3.72}
  }
}
```

**Consumers:** `portfolio_weighted` → KPI (summary). `by_etf` + `spread` →
Narration.

**Tentative narration direction:** communicate the portfolio's overall bias
(expensive growth vs. cheap value) using `portfolio_weighted`; identify which
ETF pushes that average by combining `pe`/`pb`/`ps`/`pcf` with `usd_exposure`
in `by_etf`; use `spread.delta` (already computed, no subtraction left to the
LLM) to detect whether there's a style-outlier ETF versus the rest, named
explicitly via `min`/`max.etf` — not just a bare number. Also flag if the
portfolio has low style diversity (all ETFs with similar, high valuation =
a 100% bet on one style the user may not realize they're making).

---

## Supporting data (not a principal insight): Expense ratio

Does not occupy one of the 5 slots — dropped as its own narrated insight
because comparing against yfinance's category average isn't actionable
(category is too broad, doesn't give the user a concrete replacement). Kept
in the dataset as supporting/report data:

```json
"expense_ratio": {
  "by_etf": [
    {"etf": "VOO", "expense_ratio_pct": 0.03, "usd_exposure": 1000, "annual_cost_usd": 0.30},
    {"etf": "QQQ", "expense_ratio_pct": 0.18, "usd_exposure": 700, "annual_cost_usd": 1.26}
  ],
  "portfolio_weighted_avg_pct": 0.09
}
```

**Consumers:** KPI/table on the dashboard (always visible). Narration
**only conditionally**: the LLM only mentions it when `overlap_by_etf`
already flagged a pair with a high `retained_if_removed_pct` — there, cost
can serve as a tiebreaker between two ETFs covering similar ground. Without
high overlap present, no "cheap/expensive" conclusion is forced without a
valid comparison point.

---

## Discarded angles

- **`equity_holdings` with category benchmark** — dropped from the valuation
  insight: yfinance's category ("Large Blend", etc.) is too broad to serve as
  a useful benchmark, and even if precise, it doesn't give the user a
  concrete action within their own portfolio.
- **Aggregated top holdings (raw, without distinguishing concentration)** —
  turned out to be the same calculation as holding concentration under a
  different name; not a separate insight.
- **`fund_overview`/`description`** — conceptually overlaps with what
  overlap already surfaces (two ETFs in the same text category will show
  high overlap anyway).
- **`bond_holdings`/`bond_ratings`** — only applies to fixed-income ETFs, an
  infrequent case in the MVP; weak candidate, not prioritized.

---

## General pending items (do not block closing the 5 insights)

- Distinguish, in the dataset, ETFs excluded from analysis due to
  `not_found` (invalid ticker, e.g. the real SPYM case) vs. `fetch_error`
  (timeout/network) — today `get_all_holdings` silently drops them with no
  trace.
- Holding concentration threshold (`concentration.threshold_pct`) — open, not
  yet defined.
- Concentration distribution histogram (see insight 3) — data-only for now,
  visualization shape deferred.
- Short FAQ/wiki as supporting material, for educational content that
  shouldn't be left to the LLM to redraft every run (content that could age
  poorly if regenerated with different wording each time).
