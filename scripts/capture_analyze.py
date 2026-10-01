#!/usr/bin/env python3
"""Run POST /analyze against a portfolio CSV and save the full response verbatim.

Starts the real app (uvicorn), uploads the CSV, writes the raw JSON response
to `data/captures/<csv stem>.json`, then tears the server down. Used to build
narration fixtures from a real run without re-running /analyze each time.
Overwrites an existing capture, and the response includes LLM narration text,
so a re-capture is a new snapshot, not a reproduction of the previous one.

Usage: uv run python scripts/capture_analyze.py [path/to/portfolio.csv]
  default: data/Portfolio Thunderhound - Portafolio.csv
"""

import json
import subprocess
import sys
from pathlib import Path

from smoke_test import HOST, PORT, REPO_ROOT, SmokeTestFailure, _post_analyze, _wait_for_health

DEFAULT_CSV = REPO_ROOT / "data" / "Portfolio Thunderhound - Portafolio.csv"
CAPTURES_DIR = REPO_ROOT / "data" / "captures"


def main() -> int:
    csv_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_CSV
    if not csv_path.exists():
        print(f"CSV not found: {csv_path}", file=sys.stderr)
        return 1

    server = subprocess.Popen(
        ["uv", "run", "uvicorn", "app.main:app", "--host", HOST, "--port", str(PORT)],
        cwd=REPO_ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )

    try:
        _wait_for_health()
        print(f"Server up. POSTing {csv_path.name} to /analyze ...")
        response = _post_analyze(csv_path)
    except SmokeTestFailure as e:
        print(f"FAILED: {e}", file=sys.stderr)
        return 1
    finally:
        server.terminate()
        try:
            server.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            server.kill()
            server.communicate()

    CAPTURES_DIR.mkdir(parents=True, exist_ok=True)
    out_path = CAPTURES_DIR / f"{csv_path.stem}.json"
    out_path.write_text(json.dumps(response, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved {out_path.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
