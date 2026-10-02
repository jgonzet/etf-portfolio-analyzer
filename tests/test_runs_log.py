import json
import shutil
import subprocess
from pathlib import Path

import pytest

import app.services.runs_log as runs_log
from app.services.runs_log import log_run
from app.types import GitState, LLMAnalysis

OK: LLMAnalysis = {"summary": "fine", "available": True, "prompt": "the prompt"}
NO_DATA: LLMAnalysis = {"summary": "nothing", "available": False, "error": "no_data"}
CLEAN: GitState = {"commit": "abc1234", "dirty": False, "diff": None, "untracked": []}
NO_GIT: GitState = {"commit": None, "dirty": None, "diff": None, "untracked": None}

requires_git = pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")


def read_lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines()


@pytest.fixture
def fixed_git(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(runs_log, "_git_state", lambda: CLEAN)


def test_log_run_appends_one_line_per_run_with_the_pairs(isolated_runs_log: Path, fixed_git: None) -> None:
    log_run({"overlap": OK, "valuation": NO_DATA}, "analyze", "portfolio.csv")
    log_run({"overlap": OK}, "preview", "tests/fixtures/overlap_narration.py", "prompt v2")

    first, second = [json.loads(line) for line in read_lines(isolated_runs_log)]

    assert first["source"] == "analyze"
    assert first["input"] == "portfolio.csv"
    assert first["commit"] == "abc1234"
    assert first["dirty"] is False
    assert first["untracked"] == []
    assert first["label"] is None
    assert first["pairs"] == [
        {"insight": "overlap", "prompt": "the prompt", "summary": "fine", "available": True, "error": None},
        {"insight": "valuation", "prompt": None, "summary": "nothing", "available": False, "error": "no_data"},
    ]
    assert second["source"] == "preview"
    assert second["label"] == "prompt v2"
    assert len(second["pairs"]) == 1


def test_log_run_keeps_non_ascii_text_readable(isolated_runs_log: Path, fixed_git: None) -> None:
    log_run({"overlap": {"summary": "análisis", "available": True, "prompt": "ñ"}}, "analyze")

    assert "análisis" in isolated_runs_log.read_text(encoding="utf-8")


def test_log_run_never_raises_when_the_path_is_unwritable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, fixed_git: None
) -> None:
    blocker = tmp_path / "a_file"
    blocker.write_text("not a directory")
    monkeypatch.setenv("RUNS_LOG_PATH", str(blocker / "runs.jsonl"))

    with caplog.at_level("WARNING"):
        log_run({"overlap": OK}, "analyze")

    assert "Could not write the runs log" in caplog.text


def test_log_run_starts_on_a_fresh_line_after_a_truncated_last_line(
    isolated_runs_log: Path, fixed_git: None
) -> None:
    isolated_runs_log.write_text('{"half a record": ', encoding="utf-8")  # crash mid-write, no newline

    log_run({"overlap": OK}, "analyze")

    lines = read_lines(isolated_runs_log)
    assert len(lines) == 2
    assert json.loads(lines[1])["source"] == "analyze"


def test_log_run_does_not_add_a_blank_line_when_the_file_is_well_formed(
    isolated_runs_log: Path, fixed_git: None
) -> None:
    log_run({"overlap": OK}, "analyze")
    log_run({"overlap": OK}, "analyze")

    assert len(read_lines(isolated_runs_log)) == 2


def test_relative_runs_log_path_is_anchored_to_the_repo_root_not_the_cwd(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fixed_git: None
) -> None:
    repo, elsewhere = tmp_path / "repo", tmp_path / "elsewhere"
    repo.mkdir()
    elsewhere.mkdir()
    monkeypatch.setattr(runs_log, "REPO_ROOT", repo)
    monkeypatch.setenv("RUNS_LOG_PATH", "sub/runs.jsonl")
    monkeypatch.chdir(elsewhere)

    log_run({"overlap": OK}, "analyze")

    assert (repo / "sub" / "runs.jsonl").exists()
    assert not (elsewhere / "sub").exists()


def test_default_runs_log_path_is_under_data_captures_in_the_repo_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fixed_git: None
) -> None:
    repo, elsewhere = tmp_path / "repo", tmp_path / "elsewhere"
    repo.mkdir()
    elsewhere.mkdir()
    monkeypatch.setattr(runs_log, "REPO_ROOT", repo)
    monkeypatch.delenv("RUNS_LOG_PATH")
    monkeypatch.chdir(elsewhere)  # so a broken default can only write somewhere disposable, never the real log

    log_run({"overlap": OK}, "analyze")

    assert (repo / "data" / "captures" / "runs.jsonl").exists()


# --- _git_state against a real (temporary) git repository ---------------------


def git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-c", "user.name=test", "-c", "user.email=test@example.com", *args],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A committed repo with one tracked file and one ignored pattern, set as the runs log's repo root."""
    root = tmp_path / "repo"
    root.mkdir()
    git(root, "init", "-q")
    (root / ".gitignore").write_text("ignored.txt\n")
    (root / "tracked.txt").write_text("v1\n")
    git(root, "add", ".")
    git(root, "commit", "-q", "-m", "init")
    monkeypatch.setattr(runs_log, "REPO_ROOT", root)
    return root


@requires_git
def test_git_state_of_a_clean_tree(repo: Path) -> None:
    state = runs_log._git_state()

    assert state == {
        "commit": git(repo, "rev-parse", "--short", "HEAD").strip(),
        "dirty": False,
        "diff": None,
        "untracked": [],
    }


@requires_git
def test_git_state_with_a_modified_tracked_file_carries_the_diff(repo: Path) -> None:
    (repo / "tracked.txt").write_text("v2\n")

    state = runs_log._git_state()

    assert state["dirty"] is True
    assert state["diff"] is not None and "+v2" in state["diff"]
    assert state["untracked"] == []


@requires_git
def test_git_state_with_only_an_untracked_file_is_dirty_with_no_diff_but_names_the_file(repo: Path) -> None:
    (repo / "new_module.py").write_text("print('hi')\n")

    state = runs_log._git_state()

    assert state["dirty"] is True
    assert state["diff"] is None
    assert state["untracked"] == ["new_module.py"]


@requires_git
def test_git_state_ignores_gitignored_files(repo: Path) -> None:
    (repo / "ignored.txt").write_text("secret\n")

    state = runs_log._git_state()

    assert state["dirty"] is False
    assert state["untracked"] == []


@requires_git
def test_git_state_names_untracked_files_with_non_ascii_characters_verbatim(repo: Path) -> None:
    (repo / "ñandú.txt").write_text("x\n")

    assert runs_log._git_state()["untracked"] == ["ñandú.txt"]


@requires_git
def test_git_state_is_all_none_outside_a_git_repository(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    plain = tmp_path / "plain"
    plain.mkdir()
    monkeypatch.setattr(runs_log, "REPO_ROOT", plain)

    assert runs_log._git_state() == NO_GIT


def test_git_state_is_all_none_when_git_is_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    def no_git(*args: str, **kwargs: object) -> None:
        raise FileNotFoundError("git")

    monkeypatch.setattr(runs_log.subprocess, "run", no_git)

    assert runs_log._git_state() == NO_GIT
