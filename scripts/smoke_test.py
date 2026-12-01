#!/usr/bin/env python3
"""End-to-end smoke test for POST /analyze.

Starts the real app (uvicorn), uploads `data/sample.csv`, checks /health keeps
answering while it runs, checks the response has the
full expected shape and a few sanity-checked values, then tears the server
down. Hits real yfinance/Ollama — no mocks — since the
point is to catch pipeline regressions that unit tests, which mock the
fetch layer, wouldn't.

Usage: uv run python scripts/smoke_test.py [--language es|en]  (default es)
"""

import argparse
import json
import mimetypes
import os
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TypedDict

HOST = "127.0.0.1"
PORT = 8931
BASE_URL = f"http://{HOST}:{PORT}"
REPO_ROOT = Path(__file__).parent.parent
SAMPLE_CSV = REPO_ROOT / "data" / "sample.csv"
STARTUP_TIMEOUT_SECONDS = 20.0
REQUEST_TIMEOUT_SECONDS = 300.0  # first run has to hit yfinance for every holding, uncached
HEALTH_PROBE_INTERVAL_SECONDS = 0.2
MAX_HEALTH_LATENCY_SECONDS = 0.25  # /health must answer this fast while /analyze is working

EXPECTED_RESPONSE_KEYS = {
    "sectors",
    "overlap",
    "overlap_by_etf",
    "concentration",
    "top_holdings_chart",
    "asset_class",
    "valuation",
    "data_status",
    "issues",
    "metrics_status",
    "narration",
}
EXPECTED_METRICS = {"sectors", "overlap", "concentration", "asset_class", "valuation"}


class SmokeTestFailure(Exception):
    pass


def wait_for_health() -> None:
    deadline = time.monotonic() + STARTUP_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(f"{BASE_URL}/health", timeout=2) as resp:
                if resp.status == 200:
                    return
        except (urllib.error.URLError, ConnectionError):
            pass
        time.sleep(0.3)
    raise SmokeTestFailure(f"Server didn't respond on {BASE_URL}/health within {STARTUP_TIMEOUT_SECONDS}s")


def post_analyze(csv_path: Path, language: str | None = None) -> dict:
    """POST the CSV to /analyze; without `language`, the field is omitted and the server default applies."""
    boundary = uuid.uuid4().hex
    csv_bytes = csv_path.read_bytes()
    content_type = mimetypes.guess_type(csv_path.name)[0] or "text/csv"

    language_part = (
        f'--{boundary}\r\nContent-Disposition: form-data; name="language"\r\n\r\n{language}\r\n'.encode()
        if language is not None
        else b""
    )
    body = language_part + (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{csv_path.name}"\r\n'
        f"Content-Type: {content_type}\r\n\r\n"
    ).encode() + csv_bytes + f"\r\n--{boundary}--\r\n".encode()

    request = urllib.request.Request(
        f"{BASE_URL}/analyze",
        data=body,
        method="POST",
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )

    try:
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        raise SmokeTestFailure(f"POST /analyze failed: {e.code} {e.read().decode(errors='replace')}") from e


class HealthProbes(TypedDict):
    """Latencies of the /health calls made while /analyze was in flight."""

    latencies: list[float]


def post_analyze_probing_health(csv_path: Path, language: str) -> tuple[dict, HealthProbes]:
    """POST /analyze in a thread and call /health repeatedly until it returns.

    Shows whether the server stays responsive while /analyze fetches market data.
    """
    result: dict[str, dict] = {}
    errors: list[BaseException] = []

    def run() -> None:
        try:
            result["response"] = post_analyze(csv_path, language)
        except BaseException as exc:
            errors.append(exc)

    worker = threading.Thread(target=run)
    probes: HealthProbes = {"latencies": []}
    worker.start()
    while worker.is_alive():
        started = time.monotonic()
        try:
            with urllib.request.urlopen(f"{BASE_URL}/health", timeout=REQUEST_TIMEOUT_SECONDS):
                pass
        except (urllib.error.URLError, ConnectionError) as e:
            raise SmokeTestFailure(f"/health failed while /analyze was running: {e}") from e
        if worker.is_alive():  # a probe that finished after /analyze did says nothing
            probes["latencies"].append(time.monotonic() - started)
        time.sleep(HEALTH_PROBE_INTERVAL_SECONDS)
    worker.join()
    if errors:
        raise errors[0]
    return result["response"], probes


class RunningServer:
    """Handle to the app started by `running_server`; `output` is filled in once it stops."""

    output: str = ""


@contextmanager
def running_server(extra_env: dict[str, str] | None = None) -> Iterator[RunningServer]:
    """Start the real app (uvicorn) and stop it on exit, even if the body raises.

    Doesn't wait for it to be ready: call `wait_for_health()` inside the block.
    The server's combined stdout/stderr ends up in `RunningServer.output`.
    """
    server = subprocess.Popen(
        ["uv", "run", "uvicorn", "app.main:app", "--host", HOST, "--port", str(PORT)],
        cwd=REPO_ROOT,
        env={**os.environ, **(extra_env or {})},
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    handle = RunningServer()
    try:
        yield handle
    finally:
        server.terminate()
        try:
            handle.output, _ = server.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            server.kill()
            handle.output, _ = server.communicate()


def _check(condition: bool, message: str) -> None:
    if not condition:
        raise SmokeTestFailure(message)


def _run_checks(response: dict) -> None:
    missing_keys = EXPECTED_RESPONSE_KEYS - response.keys()
    _check(not missing_keys, f"Response is missing expected keys: {missing_keys}")

    metrics_status = response["metrics_status"]
    unavailable = {name: metrics_status[name] for name in EXPECTED_METRICS if not metrics_status.get(name, {}).get("available")}
    _check(not unavailable, f"Some metrics failed to compute: {unavailable}")

    sectors = response["sectors"]
    _check(len(sectors) > 0, "No sectors returned — holdings/sector enrichment produced nothing")
    percent_total = sum(s["percent"] for s in sectors)
    _check(
        abs(percent_total - 100.0) < 1.0,
        f"Sector percentages should sum to ~100, got {percent_total}",
    )

    portfolio_asset_class = response["asset_class"]["portfolio"]
    _check(
        portfolio_asset_class["stock_pct"] > 50.0,
        f"The testing portfolios are equity-heavy, expected mostly stock_pct, got {portfolio_asset_class}",
    )

    _check(
        response["data_status"] == ("degraded" if response["issues"] else "ok"),
        f"data_status {response['data_status']!r} does not match issues {response['issues']}",
    )
    if response["issues"]:
        print(f"  WARNING: data is degraded (non-fatal): {response['issues']}")

    for insight in ("sector_exposure", "overlap", "concentration", "asset_class", "valuation"):
        narration = response["narration"][insight]
        _check("prompt" not in narration, f"Narration for {insight!r} carries its prompt in the response")
        if not narration["available"]:
            _check("error" in narration, f"Narration for {insight!r} is unavailable but carries no error category")
            print(f"  WARNING: LLM narration unavailable for {insight!r} (non-fatal): {narration['error']} — {narration['summary']}")


def _check_health_stayed_responsive(probes: HealthProbes) -> None:
    latencies = probes["latencies"]
    if not latencies:
        print("  WARNING: /analyze finished before any /health probe (warm cache?); responsiveness not checked")
        return
    slowest = max(latencies)
    _check(
        slowest < MAX_HEALTH_LATENCY_SECONDS,
        f"/health took {slowest:.2f}s while /analyze was running (limit {MAX_HEALTH_LATENCY_SECONDS}s)",
    )
    print(f"  /health stayed responsive during /analyze: {len(latencies)} probes, slowest {slowest * 1000:.0f} ms")


def _check_runs_log(path: Path, response: dict) -> None:
    _check(path.exists(), f"/analyze did not write the runs log at {path}")
    lines = path.read_text(encoding="utf-8").splitlines()
    _check(len(lines) == 1, f"Expected exactly 1 runs log line after one request, got {len(lines)}")

    record = json.loads(lines[0])
    _check(record["source"] == "analyze", f"Unexpected run source: {record['source']!r}")
    logged = {pair["insight"]: pair for pair in record["pairs"]}
    _check(
        logged.keys() == response["narration"].keys(),
        f"Runs log insights {set(logged)} differ from response narration {set(response['narration'])}",
    )
    for insight, analysis in response["narration"].items():
        _check(
            logged[insight]["available"] == analysis["available"],
            f"Logged availability for {insight!r} differs from the one in the response",
        )
        if analysis["available"]:
            _check(logged[insight]["prompt"], f"Run log has no prompt for the available insight {insight!r}")


def main() -> int:
    parser = argparse.ArgumentParser(description="End-to-end smoke test for POST /analyze.")
    parser.add_argument("--language", choices=["es", "en"], default="es", help="narration language (default es)")
    args = parser.parse_args()

    csv_path = SAMPLE_CSV
    _check(csv_path.exists(), f"Sample CSV not found at {csv_path}")

    print(f"Starting server on {BASE_URL} ...")
    # Own runs log file so smoke runs don't pollute the real data/captures/runs.jsonl.
    runs_log_dir = tempfile.TemporaryDirectory()
    runs_log = Path(runs_log_dir.name) / "runs.jsonl"
    failure: SmokeTestFailure | None = None
    try:
        with running_server({"RUNS_LOG_PATH": str(runs_log)}) as server:
            wait_for_health()
            print(f"Server up. POSTing {csv_path.name} to /analyze (language={args.language}) ...")
            response, probes = post_analyze_probing_health(csv_path, args.language)
            _check_health_stayed_responsive(probes)
            _run_checks(response)
            _check_runs_log(runs_log, response)
    except SmokeTestFailure as e:
        failure = e
    finally:
        runs_log_dir.cleanup()
    output = server.output

    if failure is not None:
        print(f"\nFAILED: {failure}")
        print("\n--- server output ---")
        print(output)
        return 1

    app_logs = [line for line in output.splitlines() if line.strip() and not line.startswith("INFO:")]
    if app_logs:
        print("\n--- server log lines (non-uvicorn-INFO) ---")
        print("\n".join(app_logs))

    print("\nOK: /analyze returned the expected shape with sane values.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
