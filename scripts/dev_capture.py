#!/usr/bin/env python3
"""Copy a saved /analyze capture to where the frontend's dev mode reads it.

`app/static/dev/capture.json` is served at `/static/dev/capture.json`; opening
`/?dev=1` on the running app makes the frontend render it instead of calling
`/analyze`. A capture may hold a real portfolio, so `app/static/dev/` is gitignored.
Overwrites the previous copy.

Usage: uv run python scripts/dev_capture.py [path/to/capture.json]
  default: the sample portfolio capture written by scripts/capture_analyze.py
"""

import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CAPTURE = REPO_ROOT / "data" / "captures" / "sample.json"
DEV_CAPTURE = REPO_ROOT / "app" / "static" / "dev" / "capture.json"


def main() -> int:
    source = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_CAPTURE
    if not source.exists():
        print(f"Capture not found: {source} (run scripts/capture_analyze.py first)", file=sys.stderr)
        return 1
    DEV_CAPTURE.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, DEV_CAPTURE)
    print(f"Copied {source.name} -> {DEV_CAPTURE.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
