"""File-backed key/value cache with per-entry expiry.

The rest of the app talks to the `CacheBackend` protocol, so the JSON
implementation here can later be swapped for SQLite / Redis / a containerized
DB without touching the market-data layer.
"""

import contextlib
import json
import logging
import os
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Protocol, TypedDict

logger = logging.getLogger(__name__)


class CacheBackend(Protocol):
    """Contract every cache implementation must satisfy."""

    def get(self, key: str) -> Any | None: ...

    def get_stale(self, key: str) -> Any | None: ...

    def age_seconds(self, key: str) -> float | None: ...

    def set(self, key: str, value: Any) -> None: ...


class _Entry(TypedDict):
    """One stored record: the value plus when it was written (epoch seconds)."""

    value: Any
    ts: float


def _json_safe(obj: object) -> object:
    """Coerce numpy scalars (from pandas' to_dict) to native Python types."""
    item = getattr(obj, "item", None)
    if callable(item):
        return item()
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


class JsonFileCache:
    """A `CacheBackend` backed by a single JSON file.

    Loaded into memory once on construction; every `set` rewrites the whole file
    atomically. `ttl_seconds <= 0` disables expiry (entries never go stale).
    A missing file is an empty cache; a corrupt one is too, with a warning, and
    the next write replaces it.

    Safe to share between threads: `set` holds a lock while it updates the store
    and rewrites the file, so concurrent writes can't lose entries. Reads take no
    lock; a single-key dict lookup is atomic. A `set` whose file write fails
    undoes its change in memory before re-raising, so one bad value or a full
    disk can't make every later write fail too.
    """

    def __init__(self, path: Path, ttl_seconds: float) -> None:
        self._path = path
        self._ttl = ttl_seconds
        self._store: dict[str, _Entry] = self._load()
        self._write_lock = threading.Lock()

    def _load(self) -> dict[str, _Entry]:
        try:
            with self._path.open(encoding="utf-8") as fh:
                data = json.load(fh)
        except FileNotFoundError:
            return {}
        except (OSError, json.JSONDecodeError):
            logger.warning("Cache file %s is unreadable; starting empty", self._path, exc_info=True)
            return {}
        if not isinstance(data, dict):
            logger.warning("Cache file %s does not hold an object; starting empty", self._path)
            return {}
        return data

    def _flush(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self._path.parent, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(self._store, fh, default=_json_safe)
            os.replace(tmp, self._path)
        except BaseException:
            with contextlib.suppress(FileNotFoundError):
                os.unlink(tmp)
            raise

    def _is_stale(self, entry: _Entry) -> bool:
        if self._ttl <= 0:
            return False
        return (time.time() - entry["ts"]) > self._ttl

    def get(self, key: str) -> Any | None:
        """Return the cached value, or None if it is missing or expired."""
        entry = self._store.get(key)
        if entry is None or self._is_stale(entry):
            return None
        return entry["value"]

    def get_stale(self, key: str) -> Any | None:
        """Return the cached value ignoring expiry, or None if never cached."""
        entry = self._store.get(key)
        return entry["value"] if entry is not None else None

    def age_seconds(self, key: str) -> float | None:
        """Return seconds since `key` was written, or None if never cached."""
        entry = self._store.get(key)
        return time.time() - entry["ts"] if entry is not None else None

    def set(self, key: str, value: Any) -> None:
        with self._write_lock:
            previous = self._store.get(key)
            self._store[key] = {"value": value, "ts": time.time()}
            try:
                self._flush()
            except BaseException:
                if previous is None:
                    del self._store[key]
                else:
                    self._store[key] = previous
                raise
