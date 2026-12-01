#!/usr/bin/env python3
"""Drive the real frontend in headless Chrome and check what it shows.

Starts the app (uvicorn), writes a small harness page to `app/static/dev/`
(git-ignored, same origin as the app) that loads `/` in an iframe, fills the
form, submits it and reads the page back, then tears everything down.
Covers the browser-side paths the dev mode skips: form validation and a 400
from the backend in Spanish, the light/dark switch, the language switch, the same 400 in English,
and a full /analyze run in English (sample portfolio plus an invalid ticker,
so the data-issues notice shows), then switching back to Spanish with those
English narrations on screen (sector names translated), and finally a
rejected upload that must clear those results, and a full run in Spanish.
The narrations of both full runs must be in the language requested (a rough
check: which language's common words dominate). The page always starts in Spanish and light
(the harness saves those choices first). Hits real yfinance/Ollama, like the smoke test.

Needs Google Chrome or Chromium on PATH. Usage: uv run python scripts/frontend_check.py
"""

import json
import re
import shutil
import subprocess
import sys
import tempfile
from html import unescape
from pathlib import Path

from smoke_test import BASE_URL, REPO_ROOT, SAMPLE_CSV, SmokeTestFailure, running_server, wait_for_health

HARNESS = REPO_ROOT / "app" / "static" / "dev" / "frontend_check.html"
CHROME_CANDIDATES = ["google-chrome", "chromium", "chromium-browser"]
CHROME_TIMEOUT_SECONDS = 600
INVALID_TICKER = "ZZZZQX"
EXPECTED_CARDS = 5

# Each step runs inside the iframe's page and resolves to what the user would see.
HARNESS_HTML = """<!doctype html><meta charset="utf-8">
<iframe id="app" style="width:1000px;height:800px"></iframe>
<pre id="result">pending</pre>
<script>
const sampleRows = __SAMPLE_ROWS__;
const invalidTicker = __INVALID_TICKER__;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function visibleText(doc, id) {
  const node = doc.getElementById(id);
  return node && !node.hidden ? node.textContent.trim() : null;
}

async function submitAndWait(win) {
  const doc = win.document;
  doc.getElementById("submit-btn").click();
  // Read right away: the submit handler shows the status before its first await,
  // and headless virtual time freezes timers while a fetch is pending.
  const statusWhileRunning = visibleText(doc, "status");
  for (let i = 0; i < 6000 && doc.getElementById("submit-btn").disabled; i++) await sleep(100);
  return {
    statusWhileRunning,
    error: visibleText(doc, "error"),
    statusAfter: visibleText(doc, "status"),
    resultsVisible: !doc.getElementById("results").hidden,
  };
}

function setMode(doc, mode) {
  const radio = doc.querySelector(`input[name="mode"][value="${mode}"]`);
  radio.checked = true;
  radio.dispatchEvent(new Event("change"));
}

function fillManual(win, rows) {
  const doc = win.document;
  setMode(doc, "manual");
  const body = doc.querySelector("#manual-table tbody");
  while (body.children.length < rows.length) doc.getElementById("add-row").click();
  [...body.children].forEach((tr, i) => {
    const [ticker, qty] = tr.querySelectorAll("input");
    ticker.value = rows[i] ? rows[i][0] : "";
    qty.value = rows[i] ? rows[i][1] : "";
  });
}

function setCsvFile(win, content) {
  const doc = win.document;
  setMode(doc, "csv");
  const transfer = new DataTransfer();
  if (content !== null) transfer.items.add(new File([content], "portfolio.csv", { type: "text/csv" }));
  doc.getElementById("csv-file").files = transfer.files;
}

function staticTexts(doc) {
  return {
    lead: doc.querySelector(".lead").textContent.trim(),
    submit: doc.getElementById("submit-btn").textContent.trim(),
    addRow: doc.getElementById("add-row").textContent.trim(),
    active: doc.querySelector('#lang-switch [aria-pressed="true"]').dataset.lang,
    lang: doc.documentElement.lang,
  };
}

function visibleNotice(doc) {
  return visibleText(doc, "narration-language");
}

async function run() {
  const frame = document.getElementById("app");
  // Same origin as the app, so this is the choice the page reads on load.
  localStorage.setItem("lang", "es");
  localStorage.setItem("theme", "light");
  frame.src = "/";
  // Wait until the app's script has run (an iframe starts as an empty about:blank document).
  for (let i = 0; i < 300; i++) {
    const btn = frame.contentDocument && frame.contentDocument.getElementById("submit-btn");
    if (btn && btn.textContent.trim()) break;
    await sleep(100);
  }
  const win = frame.contentWindow;
  const doc = win.document;
  const out = { staticTexts: staticTexts(doc) };
  out.themeAtStart = doc.documentElement.dataset.theme;
  doc.querySelector('#theme-switch [data-theme-choice="dark"]').click();
  out.themeAfterSwitch = {
    theme: doc.documentElement.dataset.theme,
    saved: localStorage.getItem("theme"),
    active: doc.querySelector('#theme-switch [aria-pressed="true"]').dataset.themeChoice,
  };

  setCsvFile(win, null);
  out.csvNoFile = await submitAndWait(win);

  fillManual(win, []);
  out.manualEmpty = await submitAndWait(win);

  fillManual(win, [["VOO", ""]]);
  out.manualIncomplete = await submitAndWait(win);

  setCsvFile(win, "ticker,quantity\\nVOO,0\\n");
  out.backend400 = await submitAndWait(win);

  doc.querySelector('#lang-switch [data-lang="en"]').click();
  out.staticTextsEn = staticTexts(doc);
  out.savedLanguage = localStorage.getItem("lang");

  setCsvFile(win, "ticker,quantity\\nVOO,0\\n");
  out.backend400En = await submitAndWait(win);

  fillManual(win, [...sampleRows, [invalidTicker, "1"]]);
  const full = await submitAndWait(win);
  full.cards = [...doc.querySelectorAll("#cards .card h2")].map((h) => h.textContent);
  full.cardErrors = [...doc.querySelectorAll("#cards .card .error")].map((p) => p.textContent);
  full.narrations = [...doc.querySelectorAll("#cards .card .narration")].map((p) => p.textContent);
  full.values = [...doc.querySelectorAll("#cards .hbar-value")].map((s) => s.textContent);
  full.issues = [...doc.querySelectorAll("#data-issues li")].map((li) => li.textContent);
  full.devBannerVisible = !doc.getElementById("dev-banner").hidden;
  full.languageNotice = visibleNotice(doc);
  out.fullRun = full;

  doc.querySelector('#lang-switch [data-lang="es"]').click();
  out.afterSwitchBack = {
    cards: [...doc.querySelectorAll("#cards .card h2")].map((h) => h.textContent),
    values: [...doc.querySelectorAll("#cards .hbar-value")].map((s) => s.textContent),
    narrations: [...doc.querySelectorAll("#cards .card .narration")].map((p) => p.textContent),
    languageNotice: visibleNotice(doc),
    sectorLabels: [...doc.querySelectorAll("#cards .card:first-child .hbar-label")].map((s) => s.textContent),
  };

  // A failed analysis must not leave the previous one's results on screen.
  setCsvFile(win, "ticker,quantity\\nVOO,0\\n");
  const failed = await submitAndWait(win);
  failed.cards = doc.querySelectorAll("#cards .card").length;
  failed.issues = doc.querySelectorAll("#data-issues li").length;
  failed.languageNotice = visibleNotice(doc);
  out.failAfterRun = failed;

  // The same sample, now in Spanish: narrations requested in Spanish, nothing left from before.
  fillManual(win, sampleRows);
  const fullEs = await submitAndWait(win);
  fullEs.cards = [...doc.querySelectorAll("#cards .card h2")].map((h) => h.textContent);
  fullEs.cardErrors = [...doc.querySelectorAll("#cards .card .error")].map((p) => p.textContent);
  fullEs.narrations = [...doc.querySelectorAll("#cards .card .narration")].map((p) => p.textContent);
  fullEs.values = [...doc.querySelectorAll("#cards .hbar-value")].map((s) => s.textContent);
  fullEs.sectorLabels = [...doc.querySelectorAll("#cards .card:first-child .hbar-label")].map((s) => s.textContent);
  fullEs.issues = [...doc.querySelectorAll("#data-issues li")].map((li) => li.textContent);
  fullEs.languageNotice = visibleNotice(doc);
  out.fullRunEs = fullEs;

  document.getElementById("result").textContent = JSON.stringify(out);
}
run().catch((err) => (document.getElementById("result").textContent = JSON.stringify({ harnessError: String(err) })));
</script>
"""


def _sample_rows() -> list[list[str]]:
    lines = SAMPLE_CSV.read_text().strip().splitlines()[1:]
    return [line.split(",") for line in lines]


def _find_chrome() -> str:
    for name in CHROME_CANDIDATES:
        path = shutil.which(name)
        if path:
            return path
    raise SmokeTestFailure(f"No Chrome/Chromium found on PATH (tried {CHROME_CANDIDATES})")


def _run_harness(chrome: str) -> dict:
    """Load the harness in headless Chrome and return the JSON it wrote into the page."""
    completed = subprocess.run(
        [
            chrome,
            "--headless=new",
            "--no-sandbox",
            "--disable-gpu",
            f"--virtual-time-budget={CHROME_TIMEOUT_SECONDS * 1000}",
            "--dump-dom",
            f"{BASE_URL}/static/dev/{HARNESS.name}",
        ],
        capture_output=True,
        text=True,
        timeout=CHROME_TIMEOUT_SECONDS,
    )
    match = re.search(r'<pre id="result">(.*?)</pre>', completed.stdout, re.DOTALL)
    if not match or match.group(1) == "pending":
        raise SmokeTestFailure("The harness never finished (no result in the page)")
    result = json.loads(unescape(match.group(1)))
    if "harnessError" in result:
        raise SmokeTestFailure(f"Harness error: {result['harnessError']}")
    return result


# Rough language check for the narrations: which language's common words dominate.
_SPANISH_WORDS = re.compile(r"\b(el|la|los|las|que|del|una|con|por)\b", re.IGNORECASE)
_ENGLISH_WORDS = re.compile(r"\b(the|and|of|with|which|this|that|is)\b", re.IGNORECASE)


def _written_in(narrations: list[str]) -> str:
    """`es` or `en`, whichever language's common words appear more often across `narrations`."""
    text = " ".join(narrations)
    return "es" if len(_SPANISH_WORDS.findall(text)) > len(_ENGLISH_WORDS.findall(text)) else "en"


def _check(condition: bool, message: str, failures: list[str]) -> None:
    if not condition:
        failures.append(message)


def _run_checks(result: dict) -> list[str]:
    failures: list[str] = []
    texts = result["staticTexts"]
    _check(
        texts["submit"] == "Analizar" and texts["lead"] and texts["active"] == "es" and texts["lang"] == "es",
        f"Static texts not filled in Spanish: {texts}",
        failures,
    )

    expected_errors = {
        "csvNoFile": "Elegí un archivo CSV.",
        "manualEmpty": "Cargá al menos una fila con ticker y quantity.",
        "manualIncomplete": "Cada fila cargada necesita ticker y quantity.",
    }
    for step, message in expected_errors.items():
        _check(result[step]["error"] == message, f"{step}: expected error {message!r}, got {result[step]}", failures)

    expected_400 = {
        "backend400": "Línea 2: la quantity tiene que ser mayor que cero.",
        "backend400En": "Line 2: the quantity must be greater than zero.",
    }
    for step, message in expected_400.items():
        bad_request = result[step]
        _check(
            bad_request["error"] == message and not bad_request["resultsVisible"],
            f"{step}: expected error {message!r}, got {bad_request}",
            failures,
        )

    _check(result["themeAtStart"] == "light", f"Theme not light at start: {result['themeAtStart']!r}", failures)
    switched = result["themeAfterSwitch"]
    _check(
        switched == {"theme": "dark", "saved": "dark", "active": "dark"},
        f"Theme switch did not apply, save and mark dark: {switched}",
        failures,
    )

    texts_en = result["staticTextsEn"]
    _check(
        texts_en["submit"] == "Analyze" and texts_en["active"] == "en" and texts_en["lang"] == "en",
        f"Static texts not switched to English: {texts_en}",
        failures,
    )
    _check(result["savedLanguage"] == "en", f"Language choice not saved: {result['savedLanguage']!r}", failures)

    full = result["fullRun"]
    _check(full["statusWhileRunning"] is not None, "fullRun: no status message while waiting", failures)
    _check(full["error"] is None, f"fullRun: unexpected error {full['error']!r}", failures)
    _check(full["statusAfter"] is None, "fullRun: status message still visible after the response", failures)
    _check(len(full["cards"]) == EXPECTED_CARDS, f"fullRun: expected {EXPECTED_CARDS} cards, got {full['cards']}", failures)
    _check(not full["cardErrors"], f"fullRun: cards failed to render: {full['cardErrors']}", failures)
    _check(len(full["narrations"]) > 0, "fullRun: no narration text shown", failures)
    _check(full["cards"][0] == "Sector exposure", f"fullRun: card titles not in English: {full['cards']}", failures)
    _check(full["languageNotice"] is None, f"fullRun: language notice shown: {full['languageNotice']!r}", failures)
    _check(_written_in(full["narrations"]) == "en", f"fullRun: narrations not in English: {full['narrations']}", failures)
    _check(
        any(re.search(r"\d\.\d+%", v) for v in full["values"]),
        f"fullRun: percentages not in English format: {full['values']}",
        failures,
    )

    back = result["afterSwitchBack"]
    _check(back["cards"][0] == "Exposición por sector", f"afterSwitchBack: titles not in Spanish: {back['cards']}", failures)
    _check(
        any(re.search(r"\d\.\d+%", v) for v in back["values"]),
        f"afterSwitchBack: percentages not in English format (used in both languages): {back['values']}",
        failures,
    )
    _check(back["narrations"] == full["narrations"], "afterSwitchBack: narrations changed without a new analysis", failures)
    _check(
        back["languageNotice"] is not None and "inglés" in back["languageNotice"],
        f"afterSwitchBack: no notice that the narrations are in English: {back['languageNotice']!r}",
        failures,
    )
    _check(
        "Tecnología" in back["sectorLabels"],
        f"afterSwitchBack: sector names not in Spanish: {back['sectorLabels']}",
        failures,
    )

    failed = result["failAfterRun"]
    _check(
        failed["error"] == "Línea 2: la quantity tiene que ser mayor que cero."
        and not failed["resultsVisible"]
        and failed["cards"] == 0
        and failed["issues"] == 0
        and failed["languageNotice"] is None,
        f"failAfterRun: the previous analysis is still on screen after a failed one: {failed}",
        failures,
    )
    es = result["fullRunEs"]
    _check(es["error"] is None, f"fullRunEs: unexpected error {es['error']!r}", failures)
    _check(len(es["cards"]) == EXPECTED_CARDS, f"fullRunEs: expected {EXPECTED_CARDS} cards, got {es['cards']}", failures)
    _check(not es["cardErrors"], f"fullRunEs: cards failed to render: {es['cardErrors']}", failures)
    _check(es["cards"][:1] == ["Exposición por sector"], f"fullRunEs: card titles not in Spanish: {es['cards']}", failures)
    _check("Tecnología" in es["sectorLabels"], f"fullRunEs: sector names not in Spanish: {es['sectorLabels']}", failures)
    _check(
        any(re.search(r"\d\.\d+%", v) for v in es["values"]),
        f"fullRunEs: percentages not in English format (used in both languages): {es['values']}",
        failures,
    )
    _check(es["languageNotice"] is None, f"fullRunEs: language notice shown: {es['languageNotice']!r}", failures)
    _check(len(es["narrations"]) > 0, "fullRunEs: no narration text shown", failures)
    _check(_written_in(es["narrations"]) == "es", f"fullRunEs: narrations not in Spanish: {es['narrations']}", failures)
    _check(
        not any(INVALID_TICKER in issue for issue in es["issues"]),
        f"fullRunEs: issues left over from the previous run: {es['issues']}",
        failures,
    )

    _check(any(INVALID_TICKER in issue for issue in full["issues"]), f"fullRun: invalid ticker not in issues: {full['issues']}", failures)
    _check(not full["devBannerVisible"], "fullRun: dev banner visible outside dev mode", failures)
    return failures


def main() -> int:
    try:
        chrome = _find_chrome()
        HARNESS.parent.mkdir(parents=True, exist_ok=True)
        HARNESS.write_text(
            HARNESS_HTML.replace("__SAMPLE_ROWS__", json.dumps(_sample_rows())).replace(
                "__INVALID_TICKER__", json.dumps(INVALID_TICKER)
            )
        )
        # Own runs log so these runs don't land in the real data/captures/runs.jsonl.
        with tempfile.TemporaryDirectory() as runs_log_dir, running_server(
            {"RUNS_LOG_PATH": str(Path(runs_log_dir) / "runs.jsonl")}
        ):
            wait_for_health()
            print("Server up. Driving the frontend (a full /analyze run takes a minute or two) ...")
            result = _run_harness(chrome)
    except (SmokeTestFailure, subprocess.TimeoutExpired) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    finally:
        HARNESS.unlink(missing_ok=True)

    print(json.dumps(result, indent=2, ensure_ascii=False))
    failures = _run_checks(result)
    for failure in failures:
        print(f"FAIL: {failure}", file=sys.stderr)
    if failures:
        return 1
    print("OK: frontend checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
