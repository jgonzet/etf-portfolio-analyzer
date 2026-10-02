"""Append-only log of narration runs, to compare prompt/answer pairs over time.

One JSON object per line (JSONL), one line per run, appended to the file at
`RUNS_LOG_PATH` (default `data/captures/runs.jsonl`, git-ignored). The shape
of a line is `app.types.RunRecord`, whose `pairs` are `app.types.RunPair` —
read those two classes for what each field means. Each line holds the exact prompt and the answer for every insight in
the run, plus the git commit and (if the tree was dirty) the diff, so any
run can be tied back to the code that produced it.

Written by `POST /analyze` on every request, and by
`scripts/preview_narration.py` for single-insight runs. Writing never
breaks the caller: a failed write only logs a warning.

The file holds real portfolio data (prompts embed it) and grows without
bound — both are known gaps, tracked as GitHub issues, not handled here.
"""

import json
import logging
import os
import subprocess
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from app.services.llm import get_ollama_model
from app.types import LLMAnalysis, RunPair, RunRecord

logger = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RUNS_LOG_PATH = REPO_ROOT / "data" / "captures" / "runs.jsonl"
GIT_TIMEOUT_SECONDS = 5.0

_write_lock = threading.Lock()


def log_run(
    narration: dict[str, LLMAnalysis],
    source: Literal["analyze", "preview"],
    input_name: str | None = None,
    label: str | None = None,
) -> None:
    """Append one run to the runs log; never raises, a failed write only logs a warning."""
    try:
        line = json.dumps(_build_record(narration, source, input_name, label), ensure_ascii=False)
        path = Path(os.environ.get("RUNS_LOG_PATH", DEFAULT_RUNS_LOG_PATH))
        with _write_lock:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as f:
                f.write(line + "\n")
    except Exception as e:
        logger.warning("Could not write the runs log: %s", e)


def _build_record(
    narration: dict[str, LLMAnalysis],
    source: Literal["analyze", "preview"],
    input_name: str | None,
    label: str | None,
) -> RunRecord:
    commit, dirty, diff = _git_state()
    pairs: list[RunPair] = [
        {
            "insight": insight,
            "prompt": analysis.get("prompt"),
            "summary": analysis["summary"],
            "available": analysis["available"],
            "error": analysis.get("error"),
        }
        for insight, analysis in narration.items()
    ]
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": source,
        "input": input_name,
        "commit": commit,
        "dirty": dirty,
        "diff": diff,
        "model": get_ollama_model(),
        "label": label,
        "pairs": pairs,
    }


def _git_state() -> tuple[str | None, bool | None, str | None]:
    """Return (short commit, dirty, diff), all `None` when git isn't usable here."""
    commit = _git("rev-parse", "--short", "HEAD")
    status = _git("status", "--porcelain")
    if commit is None or status is None:
        return None, None, None

    dirty = bool(status.strip())
    diff = _git("diff", "HEAD") if dirty else None
    return commit.strip(), dirty, diff


def _git(*args: str) -> str | None:
    """Run a git command in the repo and return its stdout, or `None` on any failure."""
    try:
        result = subprocess.run(
            ["git", *args],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            timeout=GIT_TIMEOUT_SECONDS,
            check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout
