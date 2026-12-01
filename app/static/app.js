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
const issuesBox = document.getElementById("data-issues");
const cardsBox = document.getElementById("cards");
const devBanner = document.getElementById("dev-banner");
const narrationLanguageNotice = document.getElementById("narration-language");

// The response on screen and the language its narrations were written in
// (null for a dev capture, whose language is unknown), so a language switch
// can redraw the cards without calling the backend again.
let shownData = null;
let shownNarrationLanguage = null;

// `?dev=1` loads a saved /analyze response instead of calling the backend
// (see scripts/dev_capture.py), so the cards can be tuned without waiting on the LLM.
const DEV_CAPTURE_URL = "/static/dev/capture.json";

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

// Switching language redraws what is on screen; the narrations stay in the
// language they were written in until the next analysis.
document.querySelectorAll("#lang-switch [data-lang]").forEach((button) => {
  button.addEventListener("click", () => {
    if (button.dataset.lang === LANG) return;
    setLanguage(button.dataset.lang);
    if (shownData !== null) renderResults(shownData, shownNarrationLanguage);
  });
});

applyStaticStrings();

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
      throw new Error(t("form.errorRowIncomplete"));
    }
    rows.push(`${ticker},${quantity}`);
  }
  if (rows.length === 0) {
    throw new Error(t("form.errorNoRows"));
  }
  return `ticker,quantity\n${rows.join("\n")}\n`;
}

function getPayloadFile() {
  if (currentMode() === "csv") {
    const file = csvInput.files[0];
    if (!file) throw new Error(t("form.errorNoFile"));
    return file;
  }
  const csv = buildCsvFromTable();
  return new File([csv], "portfolio.csv", { type: "text/csv" });
}

/** Show `message`, with an optional list of detail lines below it. */
function showError(message, lines = []) {
  errorEl.replaceChildren(message);
  if (lines.length > 0) {
    errorEl.appendChild(el("ul", {}, ...lines.map((line) => el("li", { text: line }))));
  }
  errorEl.hidden = false;
}

function clearMessages() {
  errorEl.hidden = true;
  errorEl.replaceChildren();
  statusEl.hidden = true;
  statusEl.textContent = "";
}

/** A dataset code from `issues` as words in the current language; an unknown code is shown as it comes. */
function datasetName(dataset) {
  const key = `issues.dataset.${dataset}`;
  const text = t(key);
  return text === key ? dataset : text;
}

function issueText(issue) {
  switch (issue.code) {
    case "etf_excluded": {
      const reasonKey = `issues.reason.${issue.reason}`;
      const reason = t(reasonKey) === reasonKey ? issue.reason : t(reasonKey);
      return t("issues.excluded", { etf: issue.etf, reason });
    }
    case "dataset_omitted":
      if (issue.dataset === "company_profiles") return t("issues.profilesOmitted", { etf: issue.etf });
      return t("issues.datasetOmitted", { etf: issue.etf, dataset: datasetName(issue.dataset) });
    case "stale_cache":
      return t("issues.staleCache", { etf: issue.etf, dataset: datasetName(issue.dataset), days: issue.age_days });
    default:
      return t("issues.unknown", { etf: issue.etf, code: issue.code });
  }
}

function renderIssues(dataStatus, issues) {
  issuesBox.replaceChildren();
  if (dataStatus !== "degraded" || issues.length === 0) return;
  const list = el("ul", {}, ...issues.map((issue) => el("li", { text: issueText(issue) })));
  issuesBox.appendChild(
    el("div", { class: "notice" }, el("strong", { text: t("issues.title") }), list),
  );
}

/** The text for a failed /analyze: its `code` in the current language, else the backend's own message. */
function apiErrorText(status, detail) {
  if (detail && typeof detail === "object" && !Array.isArray(detail)) {
    const key = `apiError.${detail.code}`;
    const text = t(key, { line: detail.line, columns: (detail.columns || []).join(", ") });
    if (text !== key) return text;
    if (detail.message) return detail.message;
  }
  if (typeof detail === "string") return detail;
  return t("error.http", { status });
}

/** A narration's text: the model's answer, or why it is unavailable in the current language. */
function narrationText(narration) {
  if (narration.available) return narration.summary;
  const key = `narration.unavailable.${narration.error}`;
  return t(key) === key ? narration.summary : t(key);
}

function buildCard(card, data) {
  const frame = el("article", { class: "card" }, el("h2", { text: t(card.titleKey) }));

  const metricsStatus = data.metrics_status[card.metricsKey];
  if (metricsStatus && metricsStatus.available === false) {
    frame.appendChild(el("p", { class: "notice", text: t("card.noData") }));
    return frame;
  }

  frame.append(...card.render(data));

  const narration = data.narration[card.narrationKey];
  if (narration) {
    frame.appendChild(
      el("p", { class: narration.available ? "narration" : "notice", text: narrationText(narration) }),
    );
  }
  return frame;
}

function renderNarrationLanguageNotice() {
  const stale = shownNarrationLanguage !== null && shownNarrationLanguage !== LANG;
  narrationLanguageNotice.hidden = !stale;
  narrationLanguageNotice.textContent = stale
    ? t("results.narrationLanguage", { language: t(`lang.name.${shownNarrationLanguage}`) })
    : "";
}

function renderResults(data, narrationLanguage) {
  shownData = data;
  shownNarrationLanguage = narrationLanguage;
  renderNarrationLanguageNotice();
  renderIssues(data.data_status, data.issues);
  cardsBox.replaceChildren();
  for (const card of INSIGHT_CARDS) {
    try {
      cardsBox.appendChild(buildCard(card, data));
    } catch (err) {
      // One broken card must not take the others down.
      const frame = el("article", { class: "card" }, el("h2", { text: t(card.titleKey) }));
      frame.appendChild(el("p", { class: "error", text: t("card.renderError", { message: err.message }) }));
      cardsBox.appendChild(frame);
    }
  }
  results.hidden = false;
}

function clearResults() {
  shownData = null;
  shownNarrationLanguage = null;
  results.hidden = true;
  devBanner.hidden = true;
  renderNarrationLanguageNotice();
  issuesBox.replaceChildren();
  cardsBox.replaceChildren();
}

async function loadDevCapture() {
  try {
    const response = await fetch(DEV_CAPTURE_URL);
    if (!response.ok) {
      showError(t("dev.noCapture", { status: response.status }));
      return;
    }
    devBanner.hidden = false;
    renderResults(await response.json(), null);
  } catch (err) {
    showError(t("dev.error", { message: err.message }));
  }
}

if (new URLSearchParams(window.location.search).get("dev") === "1") {
  loadDevCapture();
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

  // A new analysis replaces the one on screen: while it runs, or if it fails,
  // the previous portfolio's cards must not pass for this one's.
  clearResults();

  const body = new FormData();
  body.append("file", payload);
  const requestLanguage = LANG;
  body.append("language", requestLanguage);

  submitBtn.disabled = true;
  statusEl.hidden = false;
  statusEl.textContent = t("status.analyzing");

  try {
    const response = await fetch("/analyze", { method: "POST", body });
    const data = await response.json().catch(() => null);

    if (!response.ok) {
      const detail = data ? data.detail : null;
      const issueLines = detail && Array.isArray(detail.issues) ? detail.issues.map(issueText) : [];
      showError(apiErrorText(response.status, detail), issueLines);
      return;
    }

    renderResults(data, requestLanguage);
  } catch (err) {
    showError(t("error.network", { message: err.message }));
  } finally {
    submitBtn.disabled = false;
    statusEl.hidden = true;
    statusEl.textContent = "";
  }
});
