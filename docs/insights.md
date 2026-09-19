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

**Note on "narration direction" sections below:** all 5 insights are closed
as of 2026-09-18 (overlap and sector exposure closed that date; concentration,
asset class, and valuation on 2026-09-17). Their "Narration direction"/
"Visualization direction" sections and draft prompts reflect an actual
decision made in conversation with the user, not a hypothesis — still not
implemented in `llm.py` for the 4 new insights (that's Fase 2; sectors'
prompt is the one exception already wired into `llm.py` today). The design
itself isn't open for silent revision — a real change needs a new
conversation, not just an edit here.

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
was a deliberate full replacement, not an addition alongside the old field
— unlike every other insight this session, this one required touching
`app/services/llm.py`'s already-live prompt (`_build_prompt` now reads
`concentration_level` and marks `[MODERADO]`/`[ALTO]` instead of
`[CONCENTRADO]`), since `is_concentrated` was the one field from this whole
block of work that had a real, already-wired consumer outside of drafts —
see `docs/DECISIONS.md` for the full reasoning.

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

**Visualization direction (closed 2026-09-18):** a bar chart of the present
sectors only, from `sectors` (already sorted descending, no frontend
sorting needed anymore), plus a simple callout/badge next to it listing
`missing_sectors` by name — not a second chart, just a list. This is the
one insight with a real, already-live frontend consumer today
(`app/static/app.js::renderSectors`, a plain table) — that table doesn't
yet render `concentration_level`, `exposure_pct_by_etf`, or
`missing_sectors` at all; updating it is explicitly deferred to the
upcoming frontend session, not done here.

**Tentative narration prompt (draft, starting point for Fase 2 — note: this
one already has a REAL prompt live in `llm.py` today, updated in this
session to use `concentration_level`; the draft below is what a from-scratch
Fase 2 rewrite could look like, folding in `missing_sectors`, which the
current live prompt doesn't mention at all yet):**

```
Sos un analista financiero. A continuación tenés la exposición sectorial
agregada de un portfolio de ETFs, ya resuelta — sectores presentes con su
nivel de concentración, y sectores en los que el portafolio no tiene nada.

Sectores presentes (ya ordenados de mayor a menor, con qué ETF aporta más y
si están marcados por sobre-concentración):
- Technology: 70.99% ($1101.44), principalmente vía VOO (74%). Nivel: ALTO.
- Financial Services: 19.34% ($300.00), 100% vía VOO. Nivel: normal.
- ...

Sectores sin ninguna exposición: Healthcare, Real Estate, Utilities, ...

Criterio de análisis:
- Los niveles ALTO/MODERADO ya están calculados comparando cada sector
  contra un reparto parejo entre los sectores que sí tenés — no repitas ese
  cálculo ni lo cuestiones.
- Prestá atención al overlap silencioso: si un sector marcado ALTO viene de
  más de un ETF, el efecto diversificador de "tener varios ETFs" es más
  aparente que real.
- La lista de sectores sin exposición es un hecho aparte, no una alerta de
  la misma naturaleza que la concentración — mencionala siempre, incluso si
  no hay ningún sector concentrado.

Tu respuesta (4-6 oraciones, en español, directa y accionable):
1. Si hay sectores ALTO o MODERADO, identificalos y explicá el riesgo,
   priorizando los ALTO. Si no hay ninguno, indicá que la cartera está en
   un rango razonable en cuanto a concentración.
2. Mencioná los sectores sin exposición como dato aparte — no es lo mismo
   "tenés demasiado en Technology" que "no tenés nada en Real Estate", son
   dos observaciones distintas.
3. Sugerí una dirección de diversificación general, sin recomendar tickers
   o ETFs específicos.
4. No uses frases genéricas tipo "consulte a un asesor financiero".
```

---

## 2. Overlap between ETFs

**Question it answers:** of the portfolio's ETFs, which ones are buying
essentially the same underlying companies? And actionably: if I sell one ETF,
how much of that exposure do I still have covered by the others?

**Data — shared holdings** (holding level; filters `ExposureBySymbol` where
`len(exposure_by_etf) >= 2`) — closed and implemented 2026-09-18
(`app/metrics/overlap.py`):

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

**Consumers:** `shared_holdings` → expandable panel (manual exploration,
**not narrated** — never reaches the LLM prompt) **and** Chart
(`exposure_pct_by_etf` backs a per-holding pie/donut, see below).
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
4. When `expense_ratio` (see below) shows a meaningful cost gap between a
   highly-overlapping pair, cost may be worth mentioning as an additional
   tiebreaker — still a hypothesis, not re-evaluated in this pass.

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

**Tentative narration prompt (draft, starting point for Fase 2 — not
implemented, `llm.py` untouched):**

```
Sos un analista financiero. A continuación tenés cuánta superposición hay
entre los ETFs del portfolio del usuario — empresas que aparecen en más de
uno de sus ETFs a la vez.

Superposición general del portafolio: {overall_overlap_pct}% de la plata
total está en empresas que tenés repetidas en 2 o más ETFs.

ETFs con superposición por encima del promedio del portafolio (ya
identificados, ordenados de mayor a menor):
{overlap_by_etf filtrado a above_portfolio_average=true: etf, retained_if_removed_pct}

Criterio de análisis:
- overall_overlap_pct y qué ETFs están por encima del promedio ya están
  calculados — no vuelvas a compararlos ni a decidir el umbral.
- retained_if_removed_pct significa "si vendieras este ETF, qué % de esa
  plata seguirías teniendo cubierta por tus otros ETFs" — no asumas que
  "alta superposición" es necesariamente malo, puede ser una decisión
  consciente del usuario (ej: querer más exposición a ciertas empresas).
- No hagas comparaciones ETF contra ETF de a pares — el dato ya está resuelto
  a nivel portafolio.

Tu respuesta (2-4 oraciones, en español, directa):
1. Decí el nivel general de superposición del portafolio.
2. Si hay ETFs marcados por encima del promedio, nombralos — sin asumir que
   hay que vender ninguno, solo señalando el dato.
3. No sugieras qué ETF específico vender ni qué comprar en su lugar.
```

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
biggest holdings"; no frontend renders it yet (`app/static/app.js` today
only renders the `sectors` table), so this is written for the future
frontend session, not against an existing UI.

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
Chart (vertical bars, top 20 + one final bar grouping the rest, styled
separately per the constraint above).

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

**Consumers:** `portfolio` → KPI (dashboard summary) **and** the headline
narration fact. `by_etf` → KPI (per-ETF table). `bond_breakdown` /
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

**Tentative narration prompt (draft, starting point for Fase 2 — not
implemented, `llm.py` untouched):**

```
Sos un analista financiero. A continuación tenés la composición del
portfolio del usuario en acciones, bonos, cash y acciones preferentes, ya
calculada y ponderada por lo que realmente tiene invertido en cada ETF.

Composición del portafolio: {stock_pct}% acciones, {bond_pct}% bonos,
{cash_pct}% cash, {preferred_pct}% preferentes.

Respaldo por categoría, por si el usuario pregunta "¿de dónde viene esto?"
(ETF: monto en USD, % que representa dentro de esa categoría — ya ordenado
de mayor a menor):
- Bonos: {top 5 de bond_breakdown.top}, más ${bond_breakdown.rest.usd}
  ({bond_breakdown.rest.pct_of_category}%) repartido en
  {bond_breakdown.rest.count} ETFs más.
- Cash: {mismo formato con cash_breakdown}
- Preferentes: {mismo formato con preferred_breakdown}

Criterio de análisis:
- Los % de composición y de cada breakdown ya están calculados, no
  recalcules ni cuestiones esos números.
- No hay un umbral de "esto es mucho/poco" para esta métrica en particular
  — no la trates como una alerta. Simplemente informá la composición real.

Tu respuesta (2-4 oraciones, en español, directa):
1. Decí la composición del portafolio tal cual está (acciones vs. el resto).
2. Si el bond_pct, cash_pct o preferred_pct del portafolio es notoriamente
   bajo o nulo, mencionalo como dato relevante (poco colchón defensivo).
3. No entres en el detalle por ETF del respaldo (`*_breakdown`) a menos que
   el usuario pregunte específicamente por una categoría — esa parte del
   dato existe para responder ese follow-up, no para el resumen inicial.
```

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

**Rendering note (no data change, just a heads-up for the frontend
session):** `stock_pct + bond_pct + cash_pct + preferred_pct` doesn't
always add up to exactly 100 — yfinance's `convertible`/`other` categories
are dropped (see below), so a couple of percentage points can go
unaccounted for. If the frontend wants to flag that gap (e.g. a small
"X% unclassified" badge on the pie chart), it's a plain subtraction from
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
(value)? And specifically: is any ETF in the portfolio an outlier in
valuation style compared to the rest?

**What each ratio means** (same underlying idea in all 4: how many dollars
you pay per dollar of some real economic measure — higher = more expensive/
growth-styled, lower = cheaper/value-styled):
- **P/E** (price / earnings): dollars paid per dollar of company profit.
- **P/B** (price / book value): dollars paid relative to the company's
  accounting net worth (assets minus debts).
- **P/S** (price / sales): dollars paid relative to revenue — useful for
  companies that aren't profitable yet.
- **P/CF** (price / cash flow): dollars paid relative to the actual cash
  the company generates (not accounting profit — real cash).

**Narration scope decided 2026-09-17:** narration focuses on **P/E only** —
it's the most widely understood of the 4, and repeating the same
cheap/expensive verdict once per ratio would be redundant, not more
informative. `pb`, `ps`, and `pcf` — and the ETF-level `spread`/style-outlier
angle described in the original design below — are **kept exactly as they
were, untouched, not narrated for now**. Nothing was removed or trimmed:
extra data that isn't actively narrated yet is preferred over losing it, in
case this gets extended to the other 3 ratios or to ETF-level style-outlier
narration later. If/when that happens, it plugs into the same `by_etf` /
`spread` fields already in the dataset — no re-design needed, just a
decision to start narrating them too.

**Data** (yfinance's `equity_holdings` per ETF, plus, closed and implemented
2026-09-17, company-level P/E data from `app/services/market_data_provider.py
::fetch_company_profile` — the same call already used for `sector`, so P/E
came at no extra fetch cost):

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
  },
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

**Consumers:** `portfolio_weighted` → KPI (summary, all 4 ratios, unchanged).
`pe_distribution` → Chart (bar chart of the bins) **and** narration headline
material. `pe_extremes` → Narration. `by_etf` + `spread` → available data,
not currently narrated (see narration scope above).

**Narration direction (closed 2026-09-17, P/E only):**
1. State the portfolio's overall P/E positioning using `median_pe` (and,
   if there's a notable gap, mention `portfolio_weighted.pe` too as the
   ETF-level reference — the gap itself is worth a sentence when large).
2. Point to the specific companies driving that picture using
   `pe_extremes` — the LLM reads the already-sorted, already-labeled lists,
   it doesn't rank or compute anything.
3. `pe_distribution.bins` back the chart, not prose — narration shouldn't
   read out bin-by-bin counts, that's what the bar chart is for.

**Visualization direction (closed 2026-09-17):** a bar chart from
`pe_distribution.bins` (label + count per bar) — the readable alternative to
a boxplot that was considered and rejected (boxplots need the viewer to
already understand quartiles/whiskers, not assumed here). `pe_extremes`
backs a simple "most expensive / cheapest" table, no chart needed for that
part.

**Tentative narration prompt (draft, starting point for Fase 2 — not
implemented, `llm.py` untouched):**

```
Sos un analista financiero. A continuación tenés el perfil de valuación del
portfolio del usuario, a nivel empresa (P/E = cuántos dólares paga por cada
dólar de ganancia de la empresa — más alto es más caro/estilo crecimiento,
más bajo es más barato/estilo valor).

P/E mediana del portafolio (a nivel empresa): {median_pe}.
P/E promedio ponderado (a nivel ETF, dato de referencia): {portfolio_weighted.pe}.

Empresas más caras (ya ordenadas, con cuánto pesan en el portafolio):
{pe_extremes.most_expensive: symbol, pe, pct_of_portfolio}

Empresas más baratas (ya ordenadas, con cuánto pesan en el portafolio):
{pe_extremes.cheapest: symbol, pe, pct_of_portfolio}

Criterio de análisis:
- median_pe y los extremos ya están calculados y ordenados — no vuelvas a
  calcular ni cuestionar esos números.
- {companies_without_pe} empresas no tienen P/E válido (comunes en empresas
  no rentables) y ya están excluidas de todo lo anterior — no las menciones
  como un dato faltante, es esperable.
- Si median_pe y portfolio_weighted.pe difieren bastante, mencionalo: indica
  que unas pocas empresas caras están empujando el promedio hacia arriba,
  mientras la mediana refleja mejor a la mayoría.

Tu respuesta (3-5 oraciones, en español, directa):
1. Decí si el portafolio en general paga caro (crecimiento) o barato (valor)
   por sus empresas, usando la mediana como referencia principal.
2. Nombrá 1-2 empresas puntuales que expliquen ese resultado (de
   pe_extremes), priorizando las que además pesan bastante del portafolio
   (`pct_of_portfolio` alto), no solo las más extremas en P/E.
3. No entres en pb/ps/pcf ni en el detalle por ETF — quedan fuera del
   alcance de esta narración por ahora.
```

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

- Concentration distribution histogram (see insight 3) — data-only for now,
  visualization shape deferred.
- Short FAQ/wiki as supporting material, for educational content that
  shouldn't be left to the LLM to redraft every run (content that could age
  poorly if regenerated with different wording each time).
