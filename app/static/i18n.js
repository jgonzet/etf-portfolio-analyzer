"use strict";

// Every UI text lives here, one dictionary per language. Code asks for a text
// with `t("key")` (or `t("key", { name: value })` to fill `{name}` slots), and
// static HTML marks its texts with `data-i18n="key"`. Only Spanish exists for
// now; adding a language means adding a block with the same keys (#42).

const STRINGS = {
  es: {
    "page.lead":
      "Cargá tu portfolio de ETFs y obtené un análisis de sectores, concentración, clases de activo, overlap y valuación.",
    "form.modeCsv": "Subir CSV",
    "form.modeManual": "Cargar a mano",
    "form.csvLabel": "Archivo CSV con columnas",
    "form.sampleHint": "¿Querés probar? En el repo está data/sample.csv, un portfolio de ejemplo.",
    "form.actions": "acciones",
    "form.addRow": "+ fila",
    "form.submit": "Analizar",
    "form.errorRowIncomplete": "Cada fila cargada necesita ticker y quantity.",
    "form.errorNoRows": "Cargá al menos una fila con ticker y quantity.",
    "form.errorNoFile": "Elegí un archivo CSV.",

    "status.analyzing": "Analizando… (la primera llamada puede tardar si el modelo está frío)",
    "error.http": "Error {status}",
    "error.network": "No se pudo contactar la API: {message}",

    "dev.banner": "Modo dev: datos de la captura guardada, sin llamar a /analyze.",
    "dev.noCapture": "Modo dev: no hay captura (corré scripts/dev_capture.py), status {status}",
    "dev.error": "Modo dev: {message}",

    "issues.title": "Los datos están incompletos:",
    "issues.excluded": "{etf}: quedó fuera del análisis ({reason}).",
    "issues.reason.not_found": "el ticker no existe o fue dado de baja: corregilo o reemplazalo",
    "issues.reason.fetch_error": "falló la descarga: probá de nuevo en un rato",
    "issues.reason.no_holdings": "el proveedor no devolvió holdings",
    "issues.datasetOmitted": '{etf}: no se pudo obtener "{dataset}", así que algunas métricas cubren menos ETFs.',
    "issues.staleCache": '{etf}: se usaron datos guardados de hace {days} días de "{dataset}".',
    "issues.unknown": "{etf}: {code}",

    "card.noData": "No hay datos para este análisis.",
    "card.renderError": "No se pudo dibujar esta tarjeta: {message}",

    "sectors.title": "Exposición por sector",
    "sectors.present": "Sectores presentes (% del portfolio)",
    "sectors.missing": "Sectores sin exposición",

    "concentration.title": "Concentración",
    "concentration.top": "Mayores holdings (top {count} + resto)",
    "concentration.rest": "Resto ({count})",

    "assetClass.title": "Clases de activo",
    "assetClass.portfolio": "Portfolio completo",
    "assetClass.portfolioRow": "Portfolio",
    "assetClass.nonStockByEtf": "Parte de cada ETF que no son acciones (% del ETF), por tipo",
    "assetClass.allStock": "Todos los ETFs son 100% acciones.",
    "assetClass.stock": "Acciones",
    "assetClass.bond": "Bonos",
    "assetClass.cash": "Cash",
    "assetClass.preferred": "Preferred",

    "overlap.title": "Overlap entre ETFs",
    "overlap.total": "Overlap total del portfolio: {pct}",
    "overlap.retained": "Parte repetida de cada ETF",
    "overlap.retainedCaption": "% de cada ETF en empresas que también tenés por otro ETF.",
    "overlap.retainedTooltip": "{usd} seguirían en el portfolio si se quita este ETF",
    "overlap.none": "Ninguna empresa está en más de un ETF.",
    "overlap.withoutOverlap": "Sin overlap: {etfs} ({count} ETFs)",
    "overlap.split": "Empresas compartidas",
    "overlap.holdingTooltip": "{symbol}: {usd} en total entre todos tus ETFs",
    "overlap.moreShared": "y {count} más",

    "valuation.title": "Valuación (P/E)",
    "valuation.kpi":
      "P/E ponderado: {weighted} · Mediana por empresa: {median} · Empresas con P/E: {withPe} (sin P/E: {withoutPe})",
    "valuation.notAvailable": "n/d",
    "valuation.distribution": "Distribución de P/E (cantidad de empresas)",
    "valuation.distributionCaption": "Cada columna: cuántas empresas del portfolio tienen un P/E en ese rango.",
    "valuation.binTooltip": "{count} empresas con P/E {range}",
    "valuation.mostExpensive": "Más caras",
    "valuation.cheapest": "Más baratas",
    "valuation.colCompany": "Empresa",
    "valuation.colSector": "Sector",
    "valuation.colPe": "P/E",
    "valuation.colPortfolio": "% portfolio",
  },
};

const LANG = "es";

/** Return the text for `key` in the current language, with `{name}` slots filled from `params`. */
function t(key, params = {}) {
  const text = STRINGS[LANG][key];
  if (text === undefined) return key; // a missing key shows itself instead of breaking the page
  return text.replace(/\{(\w+)\}/g, (slot, name) => (name in params ? String(params[name]) : slot));
}

/** Fill every `data-i18n` (text) and `data-i18n-aria` (aria-label) element in the static HTML. */
function applyStaticStrings() {
  document.documentElement.lang = LANG;
  for (const node of document.querySelectorAll("[data-i18n]")) {
    node.textContent = t(node.dataset.i18n);
  }
  for (const node of document.querySelectorAll("[data-i18n-aria]")) {
    node.setAttribute("aria-label", t(node.dataset.i18nAria));
  }
}
