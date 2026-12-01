#!/usr/bin/env python3
"""Drive the real frontend in headless Chrome and check what it shows.

Starts the app (uvicorn), writes a small harness page to `app/static/dev/`
(git-ignored, same origin as the app) that loads `/` in an iframe, fills the
form, clicks Analizar and reads the page back, then tears everything down.
Covers the browser-side paths the dev mode skips: form validation, a 400 from
the backend, and a full /analyze run (sample portfolio plus an invalid ticker,
so the data-issues notice shows). Hits real yfinance/Ollama, like the smoke test.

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
<iframe id="app" src="/" style="width:1000px;height:800px"></iframe>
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

async function run() {
  const frame = document.getElementById("app");
  // Wait until the app's script has run (an iframe starts as an empty about:blank document).
  for (let i = 0; i < 300; i++) {
    const btn = frame.contentDocument && frame.contentDocument.getElementById("submit-btn");
    if (btn && btn.textContent.trim()) break;
    await sleep(100);
  }
  const win = frame.contentWindow;
  const doc = win.document;
  const out = {
    staticTexts: {
      lead: doc.querySelector(".lead").textContent.trim(),
      submit: doc.getElementById("submit-btn").textContent.trim(),
      addRow: doc.getElementById("add-row").textContent.trim(),
      lang: doc.documentElement.lang,
    },
  };

  setCsvFile(win, null);
  out.csvNoFile = await submitAndWait(win);

  fillManual(win, []);
  out.manualEmpty = await submitAndWait(win);

  fillManual(win, [["VOO", ""]]);
  out.manualIncomplete = await submitAndWait(win);

  setCsvFile(win, "ticker,quantity\\nVOO,0\\n");
  out.backend400 = await submitAndWait(win);

  fillManual(win, [...sampleRows, [invalidTicker, "1"]]);
  const full = await submitAndWait(win);
  full.cards = [...doc.querySelectorAll("#cards .card h2")].map((h) => h.textContent);
  full.cardErrors = [...doc.querySelectorAll("#cards .card .error")].map((p) => p.textContent);
  full.narrations = doc.querySelectorAll("#cards .card .narration").length;
  full.issues = [...doc.querySelectorAll("#data-issues li")].map((li) => li.textContent);
  full.devBannerVisible = !doc.getElementById("dev-banner").hidden;
  out.fullRun = full;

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


def _check(condition: bool, message: str, failures: list[str]) -> None:
    if not condition:
        failures.append(message)


def _run_checks(result: dict) -> list[str]:
    failures: list[str] = []
    texts = result["staticTexts"]
    _check(texts["submit"] == "Analizar" and texts["lead"] and texts["lang"] == "es", f"Static texts not filled: {texts}", failures)

    expected_errors = {
        "csvNoFile": "Elegí un archivo CSV.",
        "manualEmpty": "Cargá al menos una fila con ticker y quantity.",
        "manualIncomplete": "Cada fila cargada necesita ticker y quantity.",
    }
    for step, message in expected_errors.items():
        _check(result[step]["error"] == message, f"{step}: expected error {message!r}, got {result[step]}", failures)

    bad_request = result["backend400"]
    _check(bool(bad_request["error"]) and not bad_request["resultsVisible"], f"backend400: no error shown: {bad_request}", failures)

    full = result["fullRun"]
    _check(full["statusWhileRunning"] is not None, "fullRun: no status message while waiting", failures)
    _check(full["error"] is None, f"fullRun: unexpected error {full['error']!r}", failures)
    _check(full["statusAfter"] is None, "fullRun: status message still visible after the response", failures)
    _check(len(full["cards"]) == EXPECTED_CARDS, f"fullRun: expected {EXPECTED_CARDS} cards, got {full['cards']}", failures)
    _check(not full["cardErrors"], f"fullRun: cards failed to render: {full['cardErrors']}", failures)
    _check(full["narrations"] > 0, "fullRun: no narration text shown", failures)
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
