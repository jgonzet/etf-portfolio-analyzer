# Technical Decisions — Archive

Superseded decisions moved out of [DECISIONS.md](DECISIONS.md), verbatim and in the same order (newest at the top).

## The runs log records the names of untracked files, not their contents
**Date:** 2026-10-01
**Chose:** When a run happens with untracked (not git-ignored) files in the working tree, the run's line lists their paths in `untracked` and sets `dirty`; `diff` carries only the tracked changes and is `null` when there are none. Tracking the code version moved into its own `GitState` type, which `RunRecord` extends. The fix came from a real case found by testing: a tree with only a new, uncommitted module was recorded as `dirty: true` with an empty diff, which looked reproducible and wasn't.
**Rejected:** Storing the contents of untracked files (e.g. via `git diff --no-index`) — it would make those runs reproducible, but a stray untracked file can hold anything (data exports, credentials), and the log is a plain file that would copy it. Leaving `dirty` with an empty diff — it misleads. Dropping `dirty` for untracked-only trees — the run did differ from the commit, hiding it is worse. Refusing to run — blocks the normal flow of trying a new module before committing it.
**Reasoning:** The log's job is to tie an answer to the code that produced it; when that can't be done fully, the line should say so and name what is missing, instead of looking complete. Names are cheap, safe to store, and enough to know which files to look for. Once such a file is committed, the commit hash covers it.
**Source:** This session (2026-10-01); `app/services/runs_log.py::_git_state`, `app/types.py::GitState`. Refines the entry below, which stays valid for everything else.
**Superseded 2026-10-03:** the `untracked` list was removed too, along with the diff; `dirty` alone now says the tree differed. See the entry at the top of this file.
