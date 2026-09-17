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

**Tentative narration prompt (draft, starting point for Fase 2 — not
implemented, `llm.py` untouched):**

```
Sos un analista financiero. A continuación tenés las empresas (holdings) del
portfolio del usuario en las que más plata tiene invertida, sumando lo que
aporta cada uno de sus ETFs. El análisis de sobre-exposición ya está
resuelto en Python — no hace falta que lo vuelvas a calcular.

Datos del portfolio (empresa: sector, exposición en USD, % del portafolio,
% del sector, en cuántos ETFs aparece, nivel de sobre-exposición vs.
portafolio, nivel de sobre-exposición vs. su sector):
- NVDA (Technology): $730, 36.5% del portafolio, 62.0% del sector, 2 ETFs
  (VOO, QQQ). Sobre-exposición vs. portafolio: ALTA. Sobre-exposición vs.
  sector: MODERADA.
- ...

Criterio de análisis:
- ALTA y MODERADA ya están calculadas comparando la plata real invertida en
  cada empresa contra un reparto parejo esperado (100% dividido la cantidad
  de empresas del portafolio, o de su sector). No cuestiones ni recalcules
  ese criterio, tomalo como un dato dado.
- Priorizá las empresas marcadas ALTA. Si hay varias, dale prioridad a las
  que aparecen en pocos ETFs — esas se resuelven con una sola venta.
- Si una empresa tiene % de sector alto además de sobre-exposición de
  sector ALTA o MODERADA, señalá que la concentración de ese sector viene
  principalmente de ella.
- No listes cada empresa una por una: resumí el panorama general y bajá a
  1-2 ejemplos concretos como mucho.
- No uses frases genéricas tipo "consulte a un asesor financiero".

Tu respuesta (3-5 oraciones, en español, directa y accionable):
1. Si hay empresas marcadas ALTA, identificalas y explicá el riesgo que
   representan. Si no hay ninguna, indicá que no hay sobre-exposición
   relevante a nivel empresa.
2. Si corresponde, señalá si esa sobre-exposición viene acompañada de una
   concentración de sector fuerte (ver arriba).
3. Sugerí una dirección de acción concreta (ej: reducir posición en X),
   sin sugerir tickers/ETFs de reemplazo específicos.
```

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
- Concentration distribution histogram (see insight 3) — data-only for now,
  visualization shape deferred.
- Short FAQ/wiki as supporting material, for educational content that
  shouldn't be left to the LLM to redraft every run (content that could age
  poorly if regenerated with different wording each time).
