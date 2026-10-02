"""Append-only log of narration runs, to compare prompt/answer pairs over time.

One JSON object per line (JSONL), one line per run, appended to the file at
`RUNS_LOG_PATH` (default `data/captures/runs.jsonl`, git-ignored; a relative
path is anchored to the repository root, not the working directory). The
shape of a line is `app.types.RunRecord`, whose `pairs` are
`app.types.RunPair` — read those two classes for what each field means.
Each line holds the exact prompt and the answer for every insight in the
run, plus the code version (`app.types.GitState`), so a run can be tied back
to the code that produced it.

Written by `POST /analyze` for every request that reaches the narration step
(a rejected upload or a market-data failure leaves no line), and by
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
from app.types import GitState, LLMAnalysis, RunPair, RunRecord

logger = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RUNS_LOG_PATH = Path("data") / "captures" / "runs.jsonl"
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
        path = _runs_log_path()
        with _write_lock:
            path.parent.mkdir(parents=True, exist_ok=True)
            # A crash mid-write can leave a last line without its newline;
            # starting on a fresh line keeps that one bad line from eating this run.
            prefix = "\n" if _ends_mid_line(path) else ""
            with path.open("a", encoding="utf-8") as f:
                f.write(prefix + line + "\n")
    except Exception as e:
        logger.warning("Could not write the runs log: %s", e)


def _runs_log_path() -> Path:
    """Resolve `RUNS_LOG_PATH` (or the default); relative paths are anchored to the repo root."""
    return REPO_ROOT / os.environ.get("RUNS_LOG_PATH", DEFAULT_RUNS_LOG_PATH)


def _ends_mid_line(path: Path) -> bool:
    """Whether `path` exists, is non-empty, and its last byte isn't a newline."""
    if not path.exists() or path.stat().st_size == 0:
        return False
    with path.open("rb") as f:
        f.seek(-1, os.SEEK_END)
        return f.read(1) != b"\n"


def _build_record(
    narration: dict[str, LLMAnalysis],
    source: Literal["analyze", "preview"],
    input_name: str | None,
    label: str | None,
) -> RunRecord:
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
        **_git_state(),
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": source,
        "input": input_name,
        "model": get_ollama_model(),
        "label": label,
        "pairs": pairs,
    }


def _git_state() -> GitState:
    """Return the code version of the working tree, every field `None` when git isn't usable here."""
    commit = _git("rev-parse", "--short", "HEAD")
    diff = _git("diff", "HEAD")
    untracked = _git("ls-files", "--others", "--exclude-standard", "-z")
    if commit is None or diff is None or untracked is None:
        return {"commit": None, "dirty": None, "diff": None, "untracked": None}

    untracked_files = [path for path in untracked.split("\0") if path]
    return {
        "commit": commit.strip(),
        "dirty": bool(diff.strip()) or bool(untracked_files),
        "diff": diff if diff.strip() else None,
        "untracked": untracked_files,
    }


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
