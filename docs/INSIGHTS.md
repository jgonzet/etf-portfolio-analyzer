# Insights — Data Layer Spec

This document describes the current state of the MVP's insights: what field
enriches the shared dataset, who consumes it (chart, KPI, or LLM narration),
what the narration is meant to say, and what each chart shows.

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

**Note on "narration direction" and "visualization direction" sections
below:** all 5 insights are closed as of 2026-09-18 (overlap and sector
exposure closed that date; concentration, asset class, and valuation on
2026-09-17). Those sections reflect an actual decision made in conversation
with the user, not a hypothesis, and aren't open for silent revision — a real
change needs a new conversation, recorded here as a dated note.

**Where things live:** each insight's prompt is in `app/narration/<insight>.py`
and its charts in `app/static/cards.js`. The draft prompts this document used
to carry were removed on 2026-11-30 (#16): the code is the only copy, so the
two can't drift.

---

## 1. Sector exposure

*(This is the project's original insight, predating `app/metrics/` — it
went through an architectural realignment in an earlier session (moved from
`services/market_data.py::group_by_sector` into `app/metrics/
sector_exposure.py`, `is_concentrated` added) and a full rebuild in this one
to reach real parity with the other 4 insights, not just structural parity.
Closed 2026-09-18.)*

**Question it answers:** which industry sectors is the portfolio's money in,
summed across all ETFs — **and, just as important, which sectors does it
have zero exposure to at all?** The second half didn't exist before this
session: a portfolio can look fine by only looking at what it holds, while
silently ignoring entire sectors (e.g. zero Healthcare, zero Real Estate)
that a coverage-only view of the held sectors would never surface.

**Data** (closed and implemented 2026-09-18, `app/metrics/sector_exposure.py`):

```json
"sectors": [
  {"sector": "Technology", "total_exposure": 1101.44, "percent": 70.99,
   "exposure_by_etf": {"VOO": 815.55, "QQQ": 285.89},
   "exposure_pct_by_etf": {"VOO": 74.05, "QQQ": 25.95},
   "concentration_level": "high"},
  {"sector": "Financial Services", "total_exposure": 300.00, "percent": 19.34,
   "exposure_by_etf": {"VOO": 300.00}, "exposure_pct_by_etf": {"VOO": 100.0},
   "concentration_level": "normal"}
],
"missing_sectors": ["Basic Materials", "Communication Services", "Consumer Cyclical",
  "Consumer Defensive", "Healthcare", "Industrials", "Real Estate", "Utilities"]
```

*(2026-11-30 note: `percent` is over the holdings yfinance exposes, each ETF's top 10, not over the whole portfolio; the page label and both prompts say so. See README, "Known limitations".)*

`sectors` is now sorted by `percent` descending in Python (previously left
to the frontend to sort client-side). `exposure_pct_by_etf` is
`exposure_by_etf` re-expressed as % of *that sector's own* total (not the
portfolio) — which ETFs drive that sector's weight, without the LLM
dividing anything; same pattern as `overlap`'s `exposure_pct_by_etf`.

`concentration_level` **replaces** the old `is_concentrated`/
`CONCENTRATION_THRESHOLD_PERCENT` (a fixed 35% of the whole portfolio) with
the same fair-share mechanism used in `concentration.py`, applied at sector
level: compares a sector's real USD exposure to `total_usd / number of
distinct sectors present in the portfolio` (not the 11 known sectors —
just the ones actually held). Deliberately **stricter** multipliers than
concentration.py's holding-level 2x/3x — `SECTOR_MODERATE_MULTIPLIER = 1.5`,
`SECTOR_HIGH_MULTIPLIER = 2.0` in `sector_exposure.py`, both named constants
so they're easy to retune, a starting point rather than a final call. This
was a deliberate full replacement, not an addition alongside the old field;
the prompt marks the levels as `[MODERADO]`/`[ALTO]`.

`missing_sectors` is a plain list of names (yfinance's own 11-sector
taxonomy, see `KNOWN_SECTORS` in `sector_exposure.py`) — **deliberately no
percentages computed for it**: a missing sector is 0% by definition, nothing
to calculate. Kept simple on purpose (just presence/absence) — the useful
signal is "you have zero exposure here," not a number.

**Consumers:** `sectors` → Narration **and** Chart (bar chart, present
sectors only, already sorted descending). `missing_sectors` → Narration
**and** a simple text callout next to the chart (not a chart itself — a
"you have no exposure to: X, Y, Z" list).

**Narration direction (closed 2026-09-18):**
1. Identify sectors marked `"moderate"`/`"high"` — the LLM reads the flag,
   it doesn't compare percentages or recompute a threshold itself.
   Prioritize `"high"` sectors.
2. Use `exposure_pct_by_etf` to name which ETF(s) drive a flagged sector's
   weight — and flag the "silent overlap" case: if a concentrated sector's
   exposure comes from more than one ETF, the diversification those ETFs
   appeared to offer is more apparent than real.
3. **Always mention `missing_sectors`**, as a distinct closing point, not
   folded into the concentration discussion — "your portfolio has no
   exposure to Healthcare, Real Estate, Utilities" is a separate, standing
   fact worth stating regardless of whether anything is flagged as
   concentrated.
4. Suggest a diversification direction (e.g. reduce Technology, add a
   defensive sector) without recommending specific tickers/ETFs.

**Note 2026-12-01 (#46):** point 3 now applies only when `missing_sectors` is not empty: with nothing missing the prompt says nothing about it, because "always mention it" made the model invent missing sectors. Which points apply is decided in code (`plan_narration`), one point per flagged sector; the diversification direction is the missing sectors plus the 3 lowest-weight real sectors.

**Visualization direction (closed 2026-09-18):** a bar chart of the present
sectors only, from `sectors` (already sorted descending, no frontend
sorting needed anymore), plus a simple callout/badge next to it listing
`missing_sectors` by name — not a second chart, just a list.
— Built 2026-11-30 (#16): horizontal bars colored by `concentration_level`,
`exposure_pct_by_etf` in each bar's tooltip, `missing_sectors` as chips
below.


---

## 2. Overlap between ETFs

**Question it answers:** of the portfolio's ETFs, which ones are buying
essentially the same underlying companies? And actionably: if I sell one ETF,
how much of that exposure do I still have covered by the others?

**Data — shared holdings** (holding level; filters `ExposureBySymbol` where
`len(exposure_by_etf) >= 2`, sorted by `total_exposure` descending since
2026-11-30) — closed and implemented 2026-09-18 (`app/metrics/overlap.py`):

```json
"overlap": {
  "shared_holdings": [
    {"symbol": "NVDA", "sector": "Technology", "total_exposure": 730,
     "exposure_by_etf": {"VOO": 300, "QQQ": 280, "SPYM": 150},
     "exposure_pct_by_etf": {"VOO": 41.1, "QQQ": 38.36, "SPYM": 20.55}},
    {"symbol": "MSFT", "sector": "Technology", "total_exposure": 480,
     "exposure_by_etf": {"VOO": 250, "QQQ": 230},
     "exposure_pct_by_etf": {"VOO": 52.08, "QQQ": 47.92}}
  ],
  "overall_overlap_pct": 52.61
}
```

`exposure_pct_by_etf` is `exposure_by_etf` re-expressed as % of *that one
holding's own* total (not the portfolio) — how a single company's stake
splits dollar-wise across the ETFs that hold it. `overall_overlap_pct` is
the portfolio-wide headline: % of the portfolio's total USD sitting in
companies held by 2+ ETFs at once (`shared_holdings`' combined
`total_exposure` over `total_usd_exposure`) — deliberately simpler than
averaging `overlap_by_etf`'s per-ETF numbers (whose "if this ETF were sold"
framing doesn't add up cleanly across ETFs); this is the number that moves
sensibly as the user adds/removes ETFs while shaping a portfolio.

**Data — coverage by ETF** (ETF level, sorted by highest retained coverage
first):

```json
"overlap_by_etf": [
  {"etf": "VOO", "retained_if_removed_pct": 54.5, "retained_if_removed_usd": 545, "above_portfolio_average": true},
  {"etf": "SPYM", "retained_if_removed_pct": 50.0, "retained_if_removed_usd": 300, "above_portfolio_average": false},
  {"etf": "QQQ", "retained_if_removed_pct": 41.7, "retained_if_removed_usd": 417, "above_portfolio_average": false}
]
```

`above_portfolio_average` replaces relying on "the top of the sorted list is
worth mentioning" with an explicit, computed flag: `retained_if_removed_pct`
strictly greater than `overlap.overall_overlap_pct` (the portfolio-wide
baseline above, not a fixed cutoff) — can flag more than one ETF, not just
the single highest.

**Consumers:** `shared_holdings` → Chart only, **not narrated** — never
reaches the LLM prompt (`exposure_pct_by_etf` backs the per-holding split,
see below).
`overlap.overall_overlap_pct` → Narration headline **and** KPI. `overlap_by_etf`
→ Narration **and** Chart (bar per ETF, reusing the same sorted data, no new
fields needed for that).

**Considered and rejected during design:** pairwise ETF-vs-ETF comparison
(and any portfolio-wide score built by aggregating pairwise numbers) — both
miss the case where an ETF has heavy overlap distributed thinly across many
other ETFs (e.g. 80% covered overall, but no single other ETF individually
covers even 10% of it). `retained_if_removed_pct` already avoids this trap
by design: it sums coverage from *all other ETFs combined* per holding, not
per pair, so it stays correct — this is exactly why it's the metric kept,
not replaced.

**Narration direction (closed 2026-09-18):**
1. State `overlap.overall_overlap_pct` as the headline fact — how much of
   the portfolio sits in companies held by more than one ETF.
2. Name the ETF(s) with `above_portfolio_average: true` as the ones driving
   that number — the LLM reads the flag, it doesn't compare percentages
   itself. If several are flagged, prioritize the one with the highest
   `retained_if_removed_pct`.
3. `shared_holdings`/`exposure_pct_by_etf` back the per-holding chart, not
   prose — same rule as `pe_distribution.bins` in valuation: that's what the
   chart is for, narration doesn't read out holding-by-holding splits.

**Visualization direction (closed 2026-09-18):**
1. **Bar chart, one bar per ETF** from `overlap_by_etf` (already existed as
   data, just newly recognized as chart-worthy) — `retained_if_removed_pct`
   per ETF, same sort order.
2. **Pie/donut per shared holding** from `exposure_pct_by_etf` — for a
   holding like NVDA, shows how its dollar exposure splits across the ETFs
   that hold it. Motivation: not all overlap is unwanted — a user might be
   fine (even happy) seeing a company like NVDA split across ETFs, as a
   proxy for wanting more direct exposure to it. The chart lets the user
   judge for themselves rather than the system judging for them.

— Changed 2026-11-30 (#16), decided with the user while reviewing the built
charts: (1) the bar chart shows only ETFs with `retained_if_removed_pct > 0`;
the rest are listed by name in one line ("Sin overlap: ..."), since a column
of empty bars said nothing. (2) The per-holding donuts became one stacked
column per shared holding (each ETF's % written inside its segment, one
color per ETF across all columns), capped at the top 10 by `total_exposure`
with a "y N más" line — many donuts took too much space and read poorly.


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

**Data** (same `ExposureBySymbol` as overlap, sorted by `total_exposure`,
with `etf_count` explicit per row) — closed and implemented 2026-09-17
(`app/metrics/concentration.py`):

```json
"concentration": {
  "holdings": [
    {"symbol": "NVDA", "sector": "Technology", "total_exposure": 730,
     "pct_of_portfolio": 36.5, "pct_of_sector": 62.0, "etf_count": 2,
     "exposure_by_etf": {"VOO": 300, "QQQ": 280},
     "portfolio_overweight_level": "high", "sector_overweight_level": "moderate"}
  ]
}
```

`pct_of_sector` is the same idea as `pct_of_portfolio` but scoped to the
holding's own sector (its share of that sector's total exposure, not the
whole portfolio). `portfolio_overweight_level` / `sector_overweight_level`
are one of `"normal"`, `"moderate"`, `"high"` — Python already compares the
holding's real USD exposure against a "fair share" baseline (that universe's
total USD divided by how many distinct holdings are in it — the whole
portfolio for the first field, just that sector for the second) and
classifies the result: under 2x fair share is `"normal"`, 2x-3x is
`"moderate"` (border included), 3x or more is `"high"` (border included).
This is deliberately relative, not a fixed %, so a portfolio concentrated in
very few holdings on purpose doesn't get flagged just for being small (see
`app/metrics/concentration.py::_overweight_level`).

**Visualization direction (closed 2026-09-17)** — bar chart, top 20 + rest,
same underlying data as `holdings` but a different consumer (no LLM
involved, pure chart data). Confirmed as the right shape for "which are my
biggest holdings". — Built 2026-11-30 (#16) as horizontal bars colored by
`portfolio_overweight_level`, with `rest` as a final gray bar.

```json
"top_holdings_chart": {
  "top": [
    {"symbol": "NVDA", "sector": "Technology", "total_exposure": 730,
     "pct_of_portfolio": 36.5, "portfolio_overweight_level": "high"}
  ],
  "rest": {"total_exposure": 145, "pct_of_portfolio": 7.25, "count": 34}
}
```

Each `top` entry carries `portfolio_overweight_level` (same value as in
`holdings`, reused — not recomputed) so the future frontend can color the
bars by risk level (e.g. red/high, moderate/medium, normal/low) without
needing to cross-reference the holdings list. Deliberately minimal
otherwise: no `pct_of_sector` or `sector_overweight_level` here — this chart
is about portfolio-wide size, not sector-level detail, and the rule agreed
on is to keep this chart single-purpose (exposure + risk color only) rather
than overloading it with every field available.

**Rendering constraint for the frontend session (no data change, just a
warning):** `rest` is a single aggregate that can end up much larger than
any individual `top` bar in a portfolio spread across many small holdings
(e.g. `rest` at 80% while the largest individual holding is 15% — still a
lot of concentration in a 500+-holding portfolio). Don't put `rest` on the
same linear scale as the `top` bars — it would visually flatten legitimately
large individual holdings. `top` and `rest` are already separate fields for
this reason; render them with distinct visual treatment (e.g. different
styling, not just another bar in the same scale).

**Consumers:** `concentration.holdings` → Narration. `top_holdings_chart` →
Chart (bars, top 20 + one final bar grouping the rest, styled separately per
the constraint above).

**Narration direction (closed 2026-09-17):** the overweight levels are
already computed — the LLM's job is only to read and phrase them, never to
judge what counts as "too much" itself. Prioritize narrating holdings marked
`"high"` on either axis; if there are several, prefer the ones with a low
`etf_count` — those are the most directly actionable ("sell X, it's the root
of your overexposure"), while a `"high"` holding spread across many ETFs
reads more like a structural market pattern than something a single sale
fixes. Mention `"moderate"` holdings only if there's nothing `"high"` to
talk about, to avoid noise. Use `pct_of_sector` together with sector
exposure (insight 1) to call out when a sector's concentration is really
just one company in disguise (e.g. "your 35% in Technology is basically all
NVDA") — `sector_overweight_level` already tells the LLM when that's worth
mentioning. Don't sort or judge by `pct_of_portfolio`/`pct_of_sector` alone:
the precomputed levels are what should drive what gets mentioned.


**Note 2026-12-01 (#46):** the examples are picked in code (`plan_narration`): two at most, HIGH against the portfolio first, then fewest ETFs, then largest share of the portfolio; MODERATE only when nothing is HIGH. Each example carries its sector note and its "single sale vs. structural pattern" note already written.

**Open pending items:**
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

**Data** (yfinance's `asset_classes` per ETF, aggregated at portfolio level
weighted by `usd_exposure`) — closed and implemented 2026-09-17
(`app/metrics/asset_class.py`):

```json
"asset_class": {
  "portfolio": {"stock_pct": 98.0, "bond_pct": 1.5, "cash_pct": 0.4, "preferred_pct": 0.1},
  "by_etf": [
    {"etf": "SPYM", "usd_exposure": 300, "stock_pct": 85, "bond_pct": 10, "cash_pct": 4, "preferred_pct": 1,
     "bond_usd": 30, "cash_usd": 12, "preferred_usd": 3},
    {"etf": "VOO", "usd_exposure": 1000, "stock_pct": 99.9, "bond_pct": 0, "cash_pct": 0.1, "preferred_pct": 0,
     "bond_usd": 0, "cash_usd": 1, "preferred_usd": 0}
  ],
  "bond_breakdown": {
    "top": [
      {"etf": "SPYM", "usd": 30, "pct_of_category": 100.0}
    ],
    "rest": {"usd": 0, "pct_of_category": 0.0, "count": 0}
  },
  "cash_breakdown": {
    "top": [
      {"etf": "SPYM", "usd": 12, "pct_of_category": 92.3},
      {"etf": "VOO", "usd": 1, "pct_of_category": 7.7}
    ],
    "rest": {"usd": 0, "pct_of_category": 0.0, "count": 0}
  },
  "preferred_breakdown": {
    "top": [
      {"etf": "SPYM", "usd": 3, "pct_of_category": 100.0}
    ],
    "rest": {"usd": 0, "pct_of_category": 0.0, "count": 0}
  }
}
```

yfinance's `convertible` (convertible bonds — hybrid debt that can convert
into stock) and `other` (yfinance's uncategorized catch-all) are left out as
marginal, unless a future case shows otherwise — see `app/services/
market_data_provider.py::fetch_asset_classes`. The `bond_ranking`/
`cash_ranking`/`preferred_ranking`
fields from the original design (bare, unordered-value ETF lists) were
dropped — `*_breakdown` supersedes them with the same ordering plus the
dollar amount and % already attached, so nothing reads the old rankings
anymore.

**Consumers:** `portfolio` → Chart **and** the headline narration fact.
`by_etf` → Chart (non-stock part per ETF, see below). `bond_breakdown` /
`cash_breakdown` / `preferred_breakdown` → Narration, but only as backup for
a follow-up question, not proactively — see below.

**Narration direction (closed 2026-09-17):** this insight has two very
different jobs, not one:
1. **Headline, always said:** state the portfolio's actual composition out
   loud, straight from `portfolio` (e.g. "your portfolio is 98% stock, with
   a small 1.5% in bonds and negligible cash/preferred") — no computation
   left for the LLM here, just phrasing.
2. **Backup for "why do I have so much in X", only on demand:** each
   `*_breakdown` already answers "which ETFs, and how much of category X
   they explain" — top 5 by dollar amount plus one aggregated "everyone
   else" entry, both already carrying their % share of that category. The
   LLM reads this directly when asked; it doesn't rank or compute anything,
   it just narrates the numbers that are already there. Bond, cash and
   preferred stay three separate breakdowns on purpose — mixing them into
   one "non-stock" number would hide that they're different risks (cash is
   idle money with no market risk; bond carries rate/credit risk; preferred
   is a hybrid).

Unlike concentration, there's deliberately no `"normal"/"moderate"/"high"`
classification here — the headline `portfolio` split is just stated as-is,
without judging it as good or bad, and the breakdown data is purely
descriptive support for a follow-up question.


**Visualization direction (closed 2026-09-17)** — two charts, both reusing
data that already exists, no new fields needed:
1. **Portfolio pie/donut chart**: the 4 categories from `portfolio` as-is
   (`stock_pct`, `bond_pct`, `cash_pct`, `preferred_pct`) — the same number
   the narration headline states out loud, just visual.
2. **Stacked bar per ETF**: one bar per ETF, split into its 4 `*_pct`
   fields from `by_etf`. **Shows every ETF, no filtering** — deliberately
   not hiding "boring" near-100%-stock ETFs, since a flat stock bar is
   itself useful confirmation that an ETF has no hidden bond/cash content.
   Filtering by "significant" bond/cash content was considered and rejected
   for now: it would reintroduce the kind of hard threshold this insight
   specifically decided not to need (see narration direction above) — can
   be revisited later if the chart turns out too busy in practice.

— Changed 2026-11-30 (#16), decided with the user while reviewing the built
charts: with a ~99% stock portfolio both charts were almost entirely one
color and said nothing. Now: (1) the donut became a single thin 100% bar
with a legend of the 4 categories; (2) the per-ETF chart shows only the
non-stock part, as one stacked column per ETF (bond/cash/preferred), sorted
by that non-stock total and scaled to the largest one rather than to 100%.
ETFs with exactly 0% non-stock are left out — that drops only zeros, not a
"significant content" threshold, so the rejection above still holds.

**Rendering note (no data change, just a heads-up for the frontend
session):** `stock_pct + bond_pct + cash_pct + preferred_pct` doesn't
always add up to exactly 100 — yfinance's `convertible`/`other` categories
are dropped (see below), so a couple of percentage points can go
unaccounted for. If the frontend wants to flag that gap (e.g. a small
"X% unclassified" note by the composition bar), it's a plain subtraction from
numbers already on hand (`100 - (stock_pct + bond_pct + cash_pct +
preferred_pct)`) — no new backend field required for that either.

**Open pending item:** validate against more real portfolios before trusting
the stability of these yfinance fields for country/region ETFs — one tested
case (a country/region ETF) confirmed the expected pattern (`stockPosition`
~96%, `bondPosition` 0%, some `cashPosition`), but this isn't validated at
volume.

---

## 5. Valuation profile

**Question it answers:** is the portfolio paying a premium for what it holds
(growth) or trading cheap relative to what the underlying companies generate
(value)?

**P/E** (price / earnings): dollars paid per dollar of company profit —
higher = more expensive/growth-styled, lower = cheaper/value-styled.

**Scope:** P/E only. Narration was limited to P/E on 2026-09-17 (the most
widely understood ratio; one cheap/expensive verdict per ratio was
redundant). P/B, P/S, P/CF, the per-ETF ratios and the ETF-level spread were
kept as unused data until 2026-10-03, when the slimming review removed them
(#31): nothing read them.

**Data** (yfinance's `equity_holdings` per ETF, plus, closed and implemented
2026-09-17, company-level P/E data from `app/services/market_data_provider.py
::fetch_company_profile` — the same call already used for `sector`, so P/E
came at no extra fetch cost):

```json
"valuation": {
  "portfolio_weighted": {"pe": 26.65},
  "pe_distribution": {
    "bins": [
      {"label": "< 5", "min": null, "max": 5.0, "count": 0},
      {"label": "5-10", "min": 5.0, "max": 10.0, "count": 3},
      {"label": "10-15", "min": 10.0, "max": 15.0, "count": 5},
      {"label": "15-20", "min": 15.0, "max": 20.0, "count": 6},
      {"label": "20-25", "min": 20.0, "max": 25.0, "count": 4},
      {"label": "25-30", "min": 25.0, "max": 30.0, "count": 2},
      {"label": "30-35", "min": 30.0, "max": 35.0, "count": 1},
      {"label": "35-40", "min": 35.0, "max": 40.0, "count": 0},
      {"label": "40-45", "min": 40.0, "max": 45.0, "count": 0},
      {"label": "45-50", "min": 45.0, "max": 50.0, "count": 0},
      {"label": "50+", "min": 50.0, "max": null, "count": 1}
    ],
    "median_pe": 18.4,
    "companies_with_pe": 22,
    "companies_without_pe": 4
  },
  "pe_extremes": {
    "cheapest": [
      {"symbol": "XOM", "sector": "Energy", "pe": 8.1, "total_exposure": 120.0, "pct_of_portfolio": 3.5}
    ],
    "most_expensive": [
      {"symbol": "NVDA", "sector": "Technology", "pe": 62.3, "total_exposure": 730.0, "pct_of_portfolio": 21.4}
    ]
  }
}
```

`pe_distribution.bins` are fixed-width (5 points each, `PE_BIN_WIDTH` in
`app/metrics/valuation.py`), half-open (`min` inclusive, `max` exclusive),
up to `PE_BIN_MAX` (50), then one open `"50+"` bucket for outliers — so a
couple of very expensive companies don't force a long tail of near-empty
bins. `median_pe` is computed at **company level** (median of every
company's own P/E), which is a different base than `portfolio_weighted.pe`
(computed at **ETF level**, yfinance's own fund-wide average, dollar-weighted
across ETFs) — a gap between the two is expected, not a bug: median resists
being pulled by a few very expensive companies the way an average does,
which is itself informative (a wide gap = a handful of expensive companies
skewing the picture, the rest more modest). `pe_extremes` lists up to 5
companies each way (`PE_TOP_N`), sorted by `pe` (cheapest ascending, most
expensive descending), each carrying `total_exposure`/`pct_of_portfolio` so
narration can distinguish "expensive and a big position" from "expensive but
tiny." Companies with no meaningful trailing P/E (`pe: null` upstream —
common for unprofitable companies) are excluded from bins, median, and
extremes entirely; counted separately in `companies_without_pe`.

**Consumers:** `portfolio_weighted` → KPI **and** narration.
`pe_distribution` → Chart (bar chart of the bins) **and** narration headline
material. `pe_extremes` → Narration **and** two tables.

**Narration direction (closed 2026-09-17, P/E only):**
1. State the portfolio's overall P/E positioning using `median_pe` (and,
   if there's a notable gap, mention `portfolio_weighted.pe` too as the
   ETF-level reference — the gap itself is worth a sentence when large).
2. Point to the specific companies driving that picture using
   `pe_extremes` — the LLM reads the already-sorted, already-labeled lists,
   it doesn't rank or compute anything.
3. `pe_distribution.bins` back the chart, not prose — narration shouldn't
   read out bin-by-bin counts, that's what the bar chart is for.

**Note 2026-12-01 (#46):** point 1 now compares `median_pe` against a fixed market reference P/E (`valuation.market_comparison`, see `app/metrics/valuation.py`) instead of the gap with `portfolio_weighted.pe`, which no longer reaches the prompt. Point 2: the 3 heaviest companies of each extreme list are always named, each labeled in code within the portfolio and against the market.

**Visualization direction (closed 2026-09-17):** a bar chart from
`pe_distribution.bins` (label + count per bar) — the readable alternative to
a boxplot that was considered and rejected (boxplots need the viewer to
already understand quartiles/whiskers, not assumed here). `pe_extremes`
backs a simple "most expensive / cheapest" table, no chart needed for that
part. — Built 2026-11-30 (#16): vertical columns with each bin's count on
top and a one-line caption saying each column counts companies.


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
- **Expense ratio** — dropped as a narrated insight (comparing against
  yfinance's category average isn't actionable), then kept as supporting
  data until 2026-10-03, when the slimming review removed it (#31): nothing
  read it.

---

## General pending items (do not block closing the 5 insights)

- Concentration distribution histogram (see insight 3) — data-only for now,
  visualization shape deferred.
- Short FAQ/wiki as supporting material, for educational content that
  shouldn't be left to the LLM to redraft every run (content that could age
  poorly if regenerated with different wording each time).
