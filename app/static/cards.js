"use strict";

// One card per insight. Each `render` reads its part of the /analyze response
// and returns the card's body (chart + text); `app.js` wraps it in the card
// frame and handles "no data" / "narration unavailable". All charts are plain
// HTML/CSS, no libraries. Nothing here computes a metric: levels and
// percentages come from the backend; the only arithmetic is for display
// (scaling bars, and the non-stock total per ETF with its order). Numbers are
// formatted in the current language with the `format*` helpers of `i18n.js`.

const SERIES_COLORS = 8; // number of --series-N colors in style.css

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (key === "text") node.textContent = value;
    else if (key === "class") node.className = value;
    else node.setAttribute(key, value);
  }
  node.append(...children);
  return node;
}

function seriesColor(index) {
  return `var(--series-${index % SERIES_COLORS})`;
}

// --- chart building blocks ----------------------------------------------------

/** Horizontal bars. rows: [{label, value, display, level?, tooltip?, muted?}] */
function hbarChart(rows) {
  const max = Math.max(...rows.map((r) => r.value), 0.0001);
  const chart = el("div", { class: "hbars" });
  for (const row of rows) {
    const fill = el("div", {
      class: `hbar-fill level-${row.level || "none"}${row.muted ? " muted" : ""}`,
      style: `width: ${(row.value / max) * 100}%`,
    });
    const item = el(
      "div",
      { class: "hbar-row", ...(row.tooltip ? { title: row.tooltip } : {}) },
      el("span", { class: "hbar-label", text: row.label }),
      el("div", { class: "hbar-track" }, fill),
      el("span", { class: "hbar-value", text: row.display }),
    );
    chart.appendChild(item);
  }
  return chart;
}

const MIN_LABELED_SEGMENT = 0.12; // share of the column a segment needs to fit its label

/**
 * Vertical stacked columns. cols: [{label, display?, tooltip?, segments: [{label, value, color}]}].
 * Segments stack bottom-up; `scale` is the value that fills a whole column.
 * With `segmentLabels`, each segment tall enough to fit it shows its own percent.
 */
function stackedColumns(cols, scale, { segmentLabels = false } = {}) {
  const chart = el("div", { class: "columns" });
  for (const col of cols) {
    const total = col.segments.reduce((sum, seg) => sum + Math.max(seg.value, 0), 0);
    const bar = el("div", { class: "column-stack", style: `height: ${(total / scale) * 100}%` });
    for (const seg of col.segments) {
      if (seg.value <= 0) continue;
      const showLabel = segmentLabels && seg.value / scale >= MIN_LABELED_SEGMENT;
      bar.appendChild(
        el(
          "div",
          {
            class: "column-seg",
            style: `height: ${(seg.value / total) * 100}%; background: ${seg.color}`,
            ...(seg.label ? { title: `${seg.label}: ${formatPct(seg.value, 2)}` } : {}),
          },
          ...(showLabel ? [el("span", { class: "seg-label", text: formatPct(seg.value, 0) })] : []),
        ),
      );
    }
    // The value sits right on top of its column, not at the top of the chart.
    const area = el("div", { class: "column-area" }, el("span", { class: "column-value", text: col.display || "" }), bar);
    chart.appendChild(
      el(
        "div",
        { class: "column", ...(col.tooltip ? { title: col.tooltip } : {}) },
        area,
        el("span", { class: "column-label", text: col.label }),
      ),
    );
  }
  return chart;
}

/** Plain vertical columns. columns: [{label, value, tooltip?}] */
function columnChart(columns) {
  const max = Math.max(...columns.map((c) => c.value), 1);
  return stackedColumns(
    columns.map((c) => ({
      label: c.label,
      display: String(c.value),
      tooltip: c.tooltip,
      segments: [{ value: c.value, color: "var(--level-normal)" }],
    })),
    max,
  );
}

function legend(items) {
  const list = el("ul", { class: "legend" });
  for (const item of items) {
    list.appendChild(
      el(
        "li",
        {},
        el("span", { class: "swatch", style: `background: ${item.color}` }),
        el("span", { text: item.display ? `${item.label} ${item.display}` : item.label }),
      ),
    );
  }
  return list;
}

/**
 * One stacked bar per row. rows: [{label, display?, segments: [{label, value, color}]}].
 * `scale` is the value that fills a whole bar (100 for percent-of-whole bars).
 */
function stackedBars(rows, scale = 100) {
  const chart = el("div", { class: "stacked" });
  for (const row of rows) {
    const bar = el("div", { class: "stacked-track" });
    for (const seg of row.segments) {
      if (seg.value <= 0) continue;
      bar.appendChild(
        el("div", {
          class: "stacked-seg",
          style: `width: ${(seg.value / scale) * 100}%; background: ${seg.color}`,
          title: `${seg.label}: ${formatPct(seg.value, 2)}`,
        }),
      );
    }
    chart.appendChild(
      el(
        "div",
        { class: "stacked-row" },
        el("span", { class: "hbar-label", text: row.label }),
        bar,
        el("span", { class: "hbar-value", text: row.display || "" }),
      ),
    );
  }
  return chart;
}

function simpleTable(headers, rows) {
  const head = el("tr", {}, ...headers.map((h) => el("th", { class: h.num ? "num" : "", text: h.text })));
  const body = rows.map((cells) =>
    el("tr", {}, ...cells.map((c, i) => el("td", { class: headers[i].num ? "num" : "", text: c }))),
  );
  return el("table", {}, el("thead", {}, head), el("tbody", {}, ...body));
}

function section(title, ...content) {
  return el("div", { class: "chart-block" }, el("h4", { text: title }), ...content);
}

// --- card renderers -----------------------------------------------------------

function renderSectorsBody(data) {
  const rows = data.sectors.map((s) => ({
    label: sectorName(s.sector),
    value: s.percent,
    display: formatPct(s.percent, 2),
    level: s.concentration_level,
    tooltip: Object.entries(s.exposure_pct_by_etf)
      .map(([etf, p]) => `${etf}: ${formatPct(p)}`)
      .join(" · "),
  }));
  const body = [section(t("sectors.present"), hbarChart(rows))];
  if (data.missing_sectors.length > 0) {
    body.push(
      section(
        t("sectors.missing"),
        el("div", { class: "chips" }, ...data.missing_sectors.map((s) => el("span", { class: "chip", text: sectorName(s) }))),
      ),
    );
  }
  return body;
}

function renderConcentrationBody(data) {
  const { top, rest } = data.top_holdings_chart;
  const rows = top.map((h) => ({
    label: h.symbol,
    value: h.pct_of_portfolio,
    display: `${formatPct(h.pct_of_portfolio, 2)} · ${formatUsd(h.total_exposure)}`,
    level: h.portfolio_overweight_level,
    tooltip: sectorName(h.sector),
  }));
  rows.push({
    label: t("concentration.rest", { count: rest.count }),
    value: rest.pct_of_portfolio,
    display: `${formatPct(rest.pct_of_portfolio, 2)} · ${formatUsd(rest.total_exposure)}`,
    muted: true,
  });
  return [section(t("concentration.top", { count: top.length }), hbarChart(rows))];
}

const ASSET_CATEGORIES = [
  { key: "stock_pct", labelKey: "assetClass.stock", color: "var(--cat-stock)" },
  { key: "bond_pct", labelKey: "assetClass.bond", color: "var(--cat-bond)" },
  { key: "cash_pct", labelKey: "assetClass.cash", color: "var(--cat-cash)" },
  { key: "preferred_pct", labelKey: "assetClass.preferred", color: "var(--cat-preferred)" },
];

const NON_STOCK_CATEGORIES = ASSET_CATEGORIES.filter((c) => c.key !== "stock_pct");

function renderAssetClassBody(data) {
  const { portfolio, by_etf: byEtf } = data.asset_class;
  const composition = ASSET_CATEGORIES.map((c) => ({ label: t(c.labelKey), value: portfolio[c.key], color: c.color }));
  const body = [
    section(
      t("assetClass.portfolio"),
      stackedBars([{ label: t("assetClass.portfolioRow"), segments: composition }]),
      legend(composition.map((s) => ({ ...s, display: formatPct(s.value, 2) }))),
    ),
  ];

  // Only the ETFs holding something other than stocks; the scale is the largest of them, not 100%.
  const rows = byEtf
    .map((etf) => {
      const segments = NON_STOCK_CATEGORIES.map((c) => ({ label: t(c.labelKey), value: etf[c.key], color: c.color }));
      const total = segments.reduce((sum, seg) => sum + seg.value, 0);
      return { label: etf.etf, segments, total, display: formatPct(total, 2) };
    })
    .filter((row) => row.total > 0)
    .sort((x, y) => y.total - x.total);
  if (rows.length === 0) {
    body.push(el("p", { class: "muted-text", text: t("assetClass.allStock") }));
    return body;
  }
  body.push(
    section(
      t("assetClass.nonStockByEtf"),
      stackedColumns(rows, Math.max(...rows.map((r) => r.total))),
      legend(NON_STOCK_CATEGORIES.map((c) => ({ label: t(c.labelKey), color: c.color, display: "" }))),
    ),
  );
  return body;
}

const OVERLAP_TOP_HOLDINGS = 10;

function renderOverlapBody(data) {
  const { shared_holdings: shared, overall_overlap_pct: overall } = data.overlap;
  const body = [el("p", { class: "kpi", text: t("overlap.total", { pct: formatPct(overall, 2) }) })];
  if (shared.length === 0) {
    body.push(el("p", { class: "muted-text", text: t("overlap.none") }));
    return body;
  }

  const withOverlap = data.overlap_by_etf.filter((e) => e.retained_if_removed_pct > 0);
  const withoutOverlap = data.overlap_by_etf.filter((e) => e.retained_if_removed_pct <= 0);
  const rows = withOverlap.map((e) => ({
    label: e.etf,
    value: e.retained_if_removed_pct,
    display: formatPct(e.retained_if_removed_pct, 2),
    level: e.above_portfolio_average ? "moderate" : "normal",
    tooltip: t("overlap.retainedTooltip", { usd: formatUsd(e.retained_if_removed_usd) }),
  }));
  const retained = section(
    t("overlap.retained"),
    hbarChart(rows),
    el("p", { class: "chart-caption", text: t("overlap.retainedCaption") }),
  );
  if (withoutOverlap.length > 0) {
    retained.appendChild(
      el("p", {
        class: "muted-text",
        text: t("overlap.withoutOverlap", {
          etfs: withoutOverlap.map((e) => e.etf).join(", "),
          count: withoutOverlap.length,
        }),
      }),
    );
  }
  body.push(retained);

  // Same color for an ETF in every bar, in the order of the chart above.
  const etfColor = new Map(withOverlap.map((e, i) => [e.etf, seriesColor(i)]));
  const holdingRows = shared.slice(0, OVERLAP_TOP_HOLDINGS).map((h) => ({
    label: h.symbol,
    tooltip: t("overlap.holdingTooltip", { symbol: h.symbol, usd: formatUsd(h.total_exposure) }),
    segments: Object.entries(h.exposure_pct_by_etf).map(([etf, value]) => ({
      label: etf,
      value,
      color: etfColor.get(etf) || "var(--rest)",
    })),
  }));
  const split = section(
    t("overlap.split"),
    legend(withOverlap.map((e) => ({ label: e.etf, color: etfColor.get(e.etf), display: "" }))),
    stackedColumns(holdingRows, 100, { segmentLabels: true }),
  );
  if (shared.length > OVERLAP_TOP_HOLDINGS) {
    split.appendChild(
      el("p", { class: "muted-text", text: t("overlap.moreShared", { count: shared.length - OVERLAP_TOP_HOLDINGS }) }),
    );
  }
  body.push(split);
  return body;
}

function peRow(entry) {
  return [entry.symbol, sectorName(entry.sector), formatNumber(entry.pe, 1), formatPct(entry.pct_of_portfolio, 2)];
}

function renderValuationBody(data) {
  const { portfolio_weighted: weighted, pe_distribution: dist, pe_extremes: extremes } = data.valuation;
  const median = dist.median_pe === null ? t("valuation.notAvailable") : formatNumber(dist.median_pe, 1);
  const headers = [
    { text: t("valuation.colCompany") },
    { text: t("valuation.colSector") },
    { text: t("valuation.colPe"), num: true },
    { text: t("valuation.colPortfolio"), num: true },
  ];
  return [
    el("p", {
      class: "kpi",
      text: t("valuation.kpi", {
        weighted: formatNumber(weighted.pe, 1),
        median,
        withPe: dist.companies_with_pe,
        withoutPe: dist.companies_without_pe,
      }),
    }),
    section(
      t("valuation.distribution"),
      columnChart(
        dist.bins.map((b) => ({
          label: b.label,
          value: b.count,
          tooltip: t("valuation.binTooltip", { count: b.count, range: b.label }),
        })),
      ),
      el("p", { class: "chart-caption", text: t("valuation.distributionCaption") }),
    ),
    section(t("valuation.mostExpensive"), simpleTable(headers, extremes.most_expensive.map(peRow))),
    section(t("valuation.cheapest"), simpleTable(headers, extremes.cheapest.map(peRow))),
  ];
}

/**
 * The cards, in display order.
 * - titleKey: the card title's key in `i18n.js`.
 * - metricsKey: the insight's key in `metrics_status`.
 * - narrationKey: the insight's key in `narration`.
 */
const INSIGHT_CARDS = [
  { metricsKey: "sectors", narrationKey: "sector_exposure", titleKey: "sectors.title", render: renderSectorsBody },
  { metricsKey: "concentration", narrationKey: "concentration", titleKey: "concentration.title", render: renderConcentrationBody },
  { metricsKey: "asset_class", narrationKey: "asset_class", titleKey: "assetClass.title", render: renderAssetClassBody },
  { metricsKey: "overlap", narrationKey: "overlap", titleKey: "overlap.title", render: renderOverlapBody },
  { metricsKey: "valuation", narrationKey: "valuation", titleKey: "valuation.title", render: renderValuationBody },
];
