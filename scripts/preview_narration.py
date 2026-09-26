#!/usr/bin/env python3
"""Manual preview of an insight's narration prompt + Ollama response.

Loads that insight's frozen fixture (tests/fixtures/<insight>_narration.py),
builds the prompt via app.narration.<insight>.build_prompt, sends it through
app.services.llm.generate_narration (same OLLAMA_HOST/OLLAMA_MODEL env vars
as the real app), and prints both for manual eyeballing. Never goes through
app.narration.run_narrations — only the requested insight's Ollama call
happens, so previewing one insight never waits on the others.

No assertions — LLM output isn't scored automatically yet (see
docs/DECISIONS.md); swapping the final print()s for a check later doesn't
require restructuring anything else in this file.

Usage: uv run python scripts/preview_narration.py <insight>
  e.g. uv run python scripts/preview_narration.py sector_exposure
"""

import importlib
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))


def main() -> int:
    if len(sys.argv) != 2:
        print(f"Usage: uv run python {Path(__file__).name} <insight>", file=sys.stderr)
        return 1

    insight = sys.argv[1]

    try:
        narration_module = importlib.import_module(f"app.narration.{insight}")
    except ModuleNotFoundError:
        print(f"No narration module for {insight!r} at app/narration/{insight}.py", file=sys.stderr)
        return 1

    try:
        fixture_module = importlib.import_module(f"tests.fixtures.{insight}_narration")
    except ModuleNotFoundError:
        print(f"No fixture for {insight!r} at tests/fixtures/{insight}_narration.py", file=sys.stderr)
        return 1

    from app.services.llm import generate_narration

    prompt = narration_module.build_prompt(fixture_module.ENRICHED)
    print("--- PROMPT ---")
    print(prompt)

    result = generate_narration(prompt)
    print("\n--- RESPONSE ---")
    print(f"available: {result['available']}")
    print(result["summary"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
