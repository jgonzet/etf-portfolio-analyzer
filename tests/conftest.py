from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def isolated_runs_log(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point the runs log at a temp file for every test, so none can touch the real data/captures/runs.jsonl."""
    path = tmp_path_factory.mktemp("runs_log") / "runs.jsonl"
    monkeypatch.setenv("RUNS_LOG_PATH", str(path))
    return path
