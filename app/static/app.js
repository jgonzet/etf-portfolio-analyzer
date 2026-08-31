"use strict";

const form = document.getElementById("portfolio-form");
const csvPanel = document.getElementById("csv-panel");
const manualPanel = document.getElementById("manual-panel");
const csvInput = document.getElementById("csv-file");
const manualBody = document.querySelector("#manual-table tbody");
const addRowBtn = document.getElementById("add-row");
const submitBtn = document.getElementById("submit-btn");
const statusEl = document.getElementById("status");
const errorEl = document.getElementById("error");
const results = document.getElementById("results");
const sectorsBody = document.querySelector("#sectors-table tbody");
const analysisSummary = document.getElementById("analysis-summary");
const analysisUnavailable = document.getElementById("analysis-unavailable");

const usd = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  maximumFractionDigits: 2,
});

function currentMode() {
  return form.querySelector('input[name="mode"]:checked').value;
}

function syncPanels() {
  const manual = currentMode() === "manual";
  csvPanel.hidden = manual;
  manualPanel.hidden = !manual;
}

form.querySelectorAll('input[name="mode"]').forEach((radio) => {
  radio.addEventListener("change", syncPanels);
});

function addManualRow(ticker = "", quantity = "") {
  const tr = document.createElement("tr");

  const tickerTd = document.createElement("td");
  const tickerInput = document.createElement("input");
  tickerInput.type = "text";
  tickerInput.placeholder = "VOO";
  tickerInput.value = ticker;
  tickerInput.autocapitalize = "characters";
  tickerTd.appendChild(tickerInput);

  const qtyTd = document.createElement("td");
  const qtyInput = document.createElement("input");
  qtyInput.type = "number";
  qtyInput.min = "0";
  qtyInput.step = "any";
  qtyInput.placeholder = "10";
  qtyInput.value = quantity;
  qtyTd.appendChild(qtyInput);

  const actionsTd = document.createElement("td");
  const removeBtn = document.createElement("button");
  removeBtn.type = "button";
  removeBtn.className = "remove-row";
  removeBtn.textContent = "×";
  removeBtn.addEventListener("click", () => {
    tr.remove();
    if (manualBody.children.length === 0) addManualRow();
  });
  actionsTd.appendChild(removeBtn);

  tr.append(tickerTd, qtyTd, actionsTd);
  manualBody.appendChild(tr);
}

addRowBtn.addEventListener("click", () => addManualRow());

for (let i = 0; i < 3; i += 1) addManualRow();
syncPanels();

function buildCsvFromTable() {
  const rows = [];
  for (const tr of manualBody.children) {
    const [tickerInput, qtyInput] = tr.querySelectorAll("input");
    const ticker = tickerInput.value.trim();
    const quantity = qtyInput.value.trim();
    if (!ticker && !quantity) continue;
    if (!ticker || !quantity) {
      throw new Error("Cada fila cargada necesita ticker y quantity.");
    }
    rows.push(`${ticker},${quantity}`);
  }
  if (rows.length === 0) {
    throw new Error("Cargá al menos una fila con ticker y quantity.");
  }
  return `ticker,quantity\n${rows.join("\n")}\n`;
}

function getPayloadFile() {
  if (currentMode() === "csv") {
    const file = csvInput.files[0];
    if (!file) throw new Error("Elegí un archivo CSV.");
    return file;
  }
  const csv = buildCsvFromTable();
  return new File([csv], "portfolio.csv", { type: "text/csv" });
}

function showError(message) {
  errorEl.textContent = message;
  errorEl.hidden = false;
}

function clearMessages() {
  errorEl.hidden = true;
  errorEl.textContent = "";
  statusEl.hidden = true;
  statusEl.textContent = "";
}

function renderSectors(sectors) {
  sectorsBody.replaceChildren();
  const sorted = [...sectors].sort((a, b) => b.percent - a.percent);
  for (const s of sorted) {
    const tr = document.createElement("tr");

    const sector = document.createElement("td");
    sector.textContent = s.sector;

    const percent = document.createElement("td");
    percent.className = "num";
    percent.textContent = `${s.percent.toFixed(2)}%`;

    const exposure = document.createElement("td");
    exposure.className = "num";
    exposure.textContent = usd.format(s.total_exposure);

    const etfs = document.createElement("td");
    etfs.textContent = Object.keys(s.exposure_by_etf).join(", ");

    tr.append(sector, percent, exposure, etfs);
    sectorsBody.appendChild(tr);
  }
}

function renderAnalysis(analysis) {
  if (analysis.available) {
    analysisUnavailable.hidden = true;
    analysisUnavailable.textContent = "";
    analysisSummary.hidden = false;
    analysisSummary.textContent = analysis.summary;
  } else {
    analysisSummary.hidden = true;
    analysisSummary.textContent = "";
    analysisUnavailable.hidden = false;
    analysisUnavailable.textContent = analysis.summary;
  }
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  clearMessages();

  let payload;
  try {
    payload = getPayloadFile();
  } catch (err) {
    showError(err.message);
    return;
  }

  const body = new FormData();
  body.append("file", payload);

  submitBtn.disabled = true;
  statusEl.hidden = false;
  statusEl.textContent = "Analizando… (la primera llamada puede tardar si el modelo está frío)";

  try {
    const response = await fetch("/analyze", { method: "POST", body });
    const data = await response.json().catch(() => null);

    if (!response.ok) {
      const detail = data && data.detail ? data.detail : `Error ${response.status}`;
      showError(typeof detail === "string" ? detail : JSON.stringify(detail));
      return;
    }

    renderSectors(data.sectors);
    renderAnalysis(data.analysis);
    results.hidden = false;
  } catch (err) {
    showError(`No se pudo contactar la API: ${err.message}`);
  } finally {
    submitBtn.disabled = false;
    statusEl.hidden = true;
    statusEl.textContent = "";
  }
});
