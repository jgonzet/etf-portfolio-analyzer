"use strict";

// Every UI text lives here, one dictionary per language. Code asks for a text
// with `t("key")` (or `t("key", { name: value })` to fill `{name}` slots), and
// static HTML marks its texts with `data-i18n="key"`. Both languages have the
// same keys. Numbers are formatted per language with the `format*` helpers.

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

    "lang.switchAria": "Idioma",
    "theme.switchAria": "Tema",
    "theme.light": "Modo claro",
    "theme.dark": "Modo oscuro",
    "lang.name.es": "español",
    "lang.name.en": "inglés",
    "results.narrationLanguage":
      "Las narraciones de este análisis están en {language}: analizá de nuevo para tenerlas en español.",

    "status.analyzing": "Analizando… (la primera llamada puede tardar si el modelo está frío)",
    "error.http": "Error {status}",
    "error.network": "No se pudo contactar la API: {message}",
    "apiError.empty_file": "El archivo está vacío.",
    "apiError.invalid_csv": "El archivo no es un CSV válido en UTF-8.",
    "apiError.missing_columns": "Faltan columnas en el CSV: {columns}.",
    "apiError.duplicate_columns": "Hay columnas repetidas en el CSV (sin contar mayúsculas ni espacios): {columns}.",
    "apiError.invalid_format": "El formato del portfolio no es válido. Revisá el archivo CSV.",
    "apiError.no_positions": "El portfolio no tiene posiciones.",
    "apiError.ticker_blank": "Línea {line}: falta el ticker.",
    "apiError.quantity_blank": "Línea {line}: falta la quantity.",
    "apiError.quantity_not_finite": "Línea {line}: la quantity tiene que ser un número finito.",
    "apiError.quantity_not_positive": "Línea {line}: la quantity tiene que ser mayor que cero.",
    "apiError.market_data_failed": "No se pudieron obtener los datos de mercado. Probá de nuevo en un rato.",
    "apiError.no_holdings": "No se pudieron obtener las holdings de ningún ETF del portfolio:",

    "dev.banner": "Modo dev: datos de la captura guardada, sin llamar a /analyze.",
    "dev.noCapture": "Modo dev: no hay captura (corré scripts/dev_capture.py), status {status}",
    "dev.error": "Modo dev: {message}",

    "issues.title": "Los datos están incompletos:",
    "issues.excluded": "{etf}: quedó fuera del análisis ({reason}).",
    "issues.reason.not_found": "el ticker no existe o fue dado de baja: corregilo o reemplazalo",
    "issues.reason.fetch_error": "falló la descarga: probá de nuevo en un rato",
    "issues.reason.no_holdings": "el proveedor no devolvió holdings",
    "issues.datasetOmitted": "{etf}: no se pudo obtener {dataset}, así que algunas métricas cubren menos ETFs.",
    "issues.profilesOmitted":
      '{etf}: no se pudo obtener el sector y el P/E de algunas de sus empresas; aparecen como "No disponible".',
    "issues.staleCache": "{etf}: para {dataset} se usaron datos guardados de hace {days} días.",
    "issues.dataset.holdings": "las holdings",
    "issues.dataset.asset_classes": "las clases de activo",
    "issues.dataset.equity_holdings": "el P/E",
    "issues.dataset.company_profiles": "el sector y el P/E de sus empresas",

    "sector.Basic Materials": "Materiales básicos",
    "sector.Communication Services": "Servicios de comunicación",
    "sector.Consumer Cyclical": "Consumo cíclico",
    "sector.Consumer Defensive": "Consumo defensivo",
    "sector.Energy": "Energía",
    "sector.Financial Services": "Servicios financieros",
    "sector.Healthcare": "Salud",
    "sector.Industrials": "Industria",
    "sector.Real Estate": "Inmobiliario",
    "sector.Technology": "Tecnología",
    "sector.Utilities": "Servicios públicos",
    "sector.Unknown": "Sin sector",
    "sector.Unavailable": "No disponible",
    "issues.unknown": "{etf}: {code}",

    "card.noData": "No hay datos para este análisis.",
    "card.renderError": "No se pudo dibujar esta tarjeta: {message}",
    "narration.unavailable.no_data": "No hay datos suficientes para la narración.",
    "narration.unavailable.llm_error": "La narración no está disponible: falló la llamada al modelo.",
    "narration.unavailable.empty_response": "La narración no está disponible: el modelo respondió vacío.",
    "narration.unavailable.narrator_error": "La narración no está disponible: falló al armarse.",
    "narration.unavailable.prompt_too_long": "La narración no está disponible: los datos no entran en el contexto del modelo.",

    "sectors.title": "Exposición por sector",
    "sectors.present": "Sectores presentes (% de lo visible: las 10 mayores empresas de cada ETF)",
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
  en: {
    "page.lead":
      "Upload your ETF portfolio and get an analysis of sectors, concentration, asset classes, overlap and valuation.",
    "form.modeCsv": "Upload CSV",
    "form.modeManual": "Enter manually",
    "form.csvLabel": "CSV file with columns",
    "form.sampleHint": "Want to try it? The repo includes data/sample.csv, a sample portfolio.",
    "form.actions": "actions",
    "form.addRow": "+ row",
    "form.submit": "Analyze",
    "form.errorRowIncomplete": "Every filled row needs a ticker and a quantity.",
    "form.errorNoRows": "Enter at least one row with a ticker and a quantity.",
    "form.errorNoFile": "Choose a CSV file.",

    "lang.switchAria": "Language",
    "theme.switchAria": "Theme",
    "theme.light": "Light mode",
    "theme.dark": "Dark mode",
    "lang.name.es": "Spanish",
    "lang.name.en": "English",
    "results.narrationLanguage":
      "The narrations of this analysis are in {language}: analyze again to get them in English.",

    "status.analyzing": "Analyzing… (the first call can take a while if the model is cold)",
    "error.http": "Error {status}",
    "error.network": "Could not reach the API: {message}",
    "apiError.empty_file": "The file is empty.",
    "apiError.invalid_csv": "The file is not a valid UTF-8 CSV.",
    "apiError.missing_columns": "The CSV is missing columns: {columns}.",
    "apiError.duplicate_columns": "The CSV has repeated columns (ignoring case and spaces): {columns}.",
    "apiError.invalid_format": "The portfolio format is not valid. Check the CSV file.",
    "apiError.no_positions": "The portfolio has no positions.",
    "apiError.ticker_blank": "Line {line}: the ticker is missing.",
    "apiError.quantity_blank": "Line {line}: the quantity is missing.",
    "apiError.quantity_not_finite": "Line {line}: the quantity must be a finite number.",
    "apiError.quantity_not_positive": "Line {line}: the quantity must be greater than zero.",
    "apiError.market_data_failed": "Could not get the market data. Try again in a while.",
    "apiError.no_holdings": "Could not get the holdings of any ETF in the portfolio:",

    "dev.banner": "Dev mode: data from the saved capture, without calling /analyze.",
    "dev.noCapture": "Dev mode: no capture found (run scripts/dev_capture.py), status {status}",
    "dev.error": "Dev mode: {message}",

    "issues.title": "The data is incomplete:",
    "issues.excluded": "{etf}: left out of the analysis ({reason}).",
    "issues.reason.not_found": "the ticker does not exist or was delisted: fix or replace it",
    "issues.reason.fetch_error": "the download failed: try again in a while",
    "issues.reason.no_holdings": "the provider returned no holdings",
    "issues.datasetOmitted": "{etf}: could not get {dataset}, so some metrics cover fewer ETFs.",
    "issues.profilesOmitted":
      '{etf}: could not get the sector and P/E of some of its companies; they show as "Unavailable".',
    "issues.staleCache": "{etf}: used saved data from {days} days ago for {dataset}.",
    "issues.dataset.holdings": "its holdings",
    "issues.dataset.asset_classes": "its asset classes",
    "issues.dataset.equity_holdings": "its P/E",
    "issues.dataset.company_profiles": "the sector and P/E of its companies",

    "sector.Basic Materials": "Basic Materials",
    "sector.Communication Services": "Communication Services",
    "sector.Consumer Cyclical": "Consumer Cyclical",
    "sector.Consumer Defensive": "Consumer Defensive",
    "sector.Energy": "Energy",
    "sector.Financial Services": "Financial Services",
    "sector.Healthcare": "Healthcare",
    "sector.Industrials": "Industrials",
    "sector.Real Estate": "Real Estate",
    "sector.Technology": "Technology",
    "sector.Utilities": "Utilities",
    "sector.Unknown": "Unknown",
    "sector.Unavailable": "Unavailable",
    "issues.unknown": "{etf}: {code}",

    "card.noData": "There is no data for this analysis.",
    "card.renderError": "This card could not be drawn: {message}",
    "narration.unavailable.no_data": "There is not enough data for the narration.",
    "narration.unavailable.llm_error": "The narration is not available: the call to the model failed.",
    "narration.unavailable.empty_response": "The narration is not available: the model returned an empty answer.",
    "narration.unavailable.narrator_error": "The narration is not available: it failed to build.",
    "narration.unavailable.prompt_too_long": "The narration is not available: the data does not fit in the model's context.",

    "sectors.title": "Sector exposure",
    "sectors.present": "Sectors present (% of the visible part: each ETF's top 10 holdings)",
    "sectors.missing": "Sectors with no exposure",

    "concentration.title": "Concentration",
    "concentration.top": "Largest holdings (top {count} + rest)",
    "concentration.rest": "Rest ({count})",

    "assetClass.title": "Asset classes",
    "assetClass.portfolio": "Whole portfolio",
    "assetClass.portfolioRow": "Portfolio",
    "assetClass.nonStockByEtf": "Non-stock part of each ETF (% of the ETF), by type",
    "assetClass.allStock": "Every ETF is 100% stocks.",
    "assetClass.stock": "Stocks",
    "assetClass.bond": "Bonds",
    "assetClass.cash": "Cash",
    "assetClass.preferred": "Preferred",

    "overlap.title": "Overlap between ETFs",
    "overlap.total": "Total portfolio overlap: {pct}",
    "overlap.retained": "Repeated part of each ETF",
    "overlap.retainedCaption": "% of each ETF in companies you also hold through another ETF.",
    "overlap.retainedTooltip": "{usd} would stay in the portfolio if this ETF were removed",
    "overlap.none": "No company is in more than one ETF.",
    "overlap.withoutOverlap": "No overlap: {etfs} ({count} ETFs)",
    "overlap.split": "Shared companies",
    "overlap.holdingTooltip": "{symbol}: {usd} in total across all your ETFs",
    "overlap.moreShared": "and {count} more",

    "valuation.title": "Valuation (P/E)",
    "valuation.kpi":
      "Weighted P/E: {weighted} · Median per company: {median} · Companies with P/E: {withPe} (without P/E: {withoutPe})",
    "valuation.notAvailable": "n/a",
    "valuation.distribution": "P/E distribution (number of companies)",
    "valuation.distributionCaption": "Each column: how many companies in the portfolio have a P/E in that range.",
    "valuation.binTooltip": "{count} companies with P/E {range}",
    "valuation.mostExpensive": "Most expensive",
    "valuation.cheapest": "Cheapest",
    "valuation.colCompany": "Company",
    "valuation.colSector": "Sector",
    "valuation.colPe": "P/E",
    "valuation.colPortfolio": "% portfolio",
  },
};

const LANGUAGES = ["es", "en"];
const LANG_STORAGE_KEY = "lang";

// Locale used to format numbers in each language (thousands and decimal separators).
// Both use the English format: the narrations quote the numbers as Python
// writes them ("33.71%"), so a Spanish format on the page would put two formats
// side by side in the same card.
const NUMBER_LOCALES = { es: "en-US", en: "en-US" };

/** The saved choice, else the browser's language when it is Spanish, else English. */
function initialLanguage() {
  let saved = null;
  try {
    saved = window.localStorage.getItem(LANG_STORAGE_KEY);
  } catch {
    // storage blocked: fall through to the browser's language
  }
  if (LANGUAGES.includes(saved)) return saved;
  return (navigator.language || "").toLowerCase().startsWith("es") ? "es" : "en";
}

let LANG = initialLanguage();

/** Switch the UI language, remember it, and refill the static texts. */
function setLanguage(lang) {
  LANG = lang;
  try {
    window.localStorage.setItem(LANG_STORAGE_KEY, lang);
  } catch {
    // not remembered across visits, still switched for this one
  }
  applyStaticStrings();
}

/** Return the text for `key` in the current language, with `{name}` slots filled from `params`. */
function t(key, params = {}) {
  const text = STRINGS[LANG][key];
  if (text === undefined) return key; // a missing key shows itself instead of breaking the page
  return text.replace(/\{(\w+)\}/g, (slot, name) => (name in params ? String(params[name]) : slot));
}

/** A provider sector name in the current language; a name not in the dictionary is shown as it comes. */
function sectorName(name) {
  const key = `sector.${name}`;
  const text = t(key);
  return text === key ? name : text;
}

/** `value` with exactly `digits` decimals, in the current language's format. */
function formatNumber(value, digits) {
  return new Intl.NumberFormat(NUMBER_LOCALES[LANG], {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(value);
}

/** `value` (already a percent, e.g. 14.4) as "14.40%" / "14,40%". */
function formatPct(value, digits = 1) {
  return `${formatNumber(value, digits)}%`;
}

/** Whole US dollars, e.g. "$1,234" / "$ 1.234". */
function formatUsd(value) {
  return new Intl.NumberFormat(NUMBER_LOCALES[LANG], {
    style: "currency",
    currency: "USD",
    currencyDisplay: "narrowSymbol",
    maximumFractionDigits: 0,
  }).format(value);
}

/** Fill every `data-i18n` (text), `data-i18n-aria` (aria-label) and `data-i18n-title` (tooltip) element in the static HTML, and mark the active language. */
function applyStaticStrings() {
  document.documentElement.lang = LANG;
  for (const button of document.querySelectorAll("[data-lang]")) {
    button.setAttribute("aria-pressed", String(button.dataset.lang === LANG));
  }
  for (const node of document.querySelectorAll("[data-i18n]")) {
    node.textContent = t(node.dataset.i18n);
  }
  for (const node of document.querySelectorAll("[data-i18n-aria]")) {
    node.setAttribute("aria-label", t(node.dataset.i18nAria));
  }
  for (const node of document.querySelectorAll("[data-i18n-title]")) {
    node.setAttribute("title", t(node.dataset.i18nTitle));
  }
}
