#!/usr/bin/env python3
"""Manual preview of an insight's narration prompt + Ollama response.

Loads that insight's frozen fixture (tests/fixtures/<insight>_narration.py),
or, with --capture, a full /analyze response saved by capture_analyze.py,
builds the prompt in --language (default es) via
app.narration.<insight>.build_prompt, sends it through
app.services.llm.generate_narration (same OLLAMA_HOST/OLLAMA_MODEL env vars
as the real app), and prints both for manual eyeballing. Never goes through
app.narration.run_narrations — only the requested insight's Ollama call
happens, so previewing one insight never waits on the others.

No assertions — LLM output isn't scored automatically yet (see
docs/DECISIONS.md); swapping the final print()s for a check later doesn't
require restructuring anything else in this file.

Each run is also appended to the runs log (see app/services/runs_log.py), so
prompt/answer pairs from different versions of a prompt can be compared later.

The fixtures are git-ignored slices of a capture (local dev tool, not
committed), so a fresh clone has none until one is built from a capture;
--capture reads a full capture directly instead. The prompt length is printed.

Usage: uv run python scripts/preview_narration.py <insight> [--language es|en] [--label "note"] [--capture path.json]
  e.g. uv run python scripts/preview_narration.py sector_exposure --label "prompt v2"
       uv run python scripts/preview_narration.py concentration --capture "data/captures/<name>.json"
       uv run python scripts/preview_narration.py overlap --language en --capture data/captures/sample.json
"""

import argparse
import importlib
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))


def main() -> int:
    parser = argparse.ArgumentParser(description="Preview one insight's narration prompt + Ollama response.")
    parser.add_argument("insight")
    parser.add_argument("--language", choices=["es", "en"], default="es", help="language of the prompt (default es)")
    parser.add_argument("--label", default=None, help="free-text note stored with the run in the runs log")
    parser.add_argument(
        "--capture",
        type=Path,
        default=None,
        help="build the prompt from this full /analyze response (JSON) instead of the fixture",
    )
    args = parser.parse_args()

    insight = args.insight

    try:
        narration_module = importlib.import_module(f"app.narration.{insight}")
    except ModuleNotFoundError:
        print(f"No narration module for {insight!r} at app/narration/{insight}.py", file=sys.stderr)
        return 1

    if args.capture is not None:
        if not args.capture.exists():
            print(f"Capture not found: {args.capture}", file=sys.stderr)
            return 1
        # The response carries every metric's output next to the narration, so
        # it can stand in as `enriched` (the narrators read only their own keys).
        enriched = json.loads(args.capture.read_text(encoding="utf-8"))
        source = str(args.capture)
    else:
        try:
            fixture_module = importlib.import_module(f"tests.fixtures.{insight}_narration")
        except ModuleNotFoundError:
            print(f"No fixture for {insight!r} at tests/fixtures/{insight}_narration.py", file=sys.stderr)
            return 1
        enriched = fixture_module.ENRICHED
        source = f"tests/fixtures/{insight}_narration.py"

    from app.services.llm import generate_narration
    from app.services.runs_log import log_run

    prompt = narration_module.build_prompt(enriched, args.language)
    print(f"--- PROMPT ({len(prompt)} characters, from {source}) ---")
    print(prompt)

    result = generate_narration(prompt)
    print("\n--- RESPONSE ---")
    print(f"available: {result['available']}")
    print(result["summary"])

    log_run({insight: result}, "preview", source, args.label)
    return 0


if __name__ == "__main__":
    sys.exit(main())
