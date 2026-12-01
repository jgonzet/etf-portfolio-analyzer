import json
import threading
from pathlib import Path

import numpy as np
import pytest

from app.services.cache import JsonFileCache


def test_set_then_get_roundtrips_the_value(tmp_path: Path) -> None:
    cache = JsonFileCache(tmp_path / "c.json", ttl_seconds=60)

    cache.set("VOO", [{"Symbol": "NVDA", "holding_percent": 0.3}])

    assert cache.get("VOO") == [{"Symbol": "NVDA", "holding_percent": 0.3}]


def test_get_returns_none_for_missing_key(tmp_path: Path) -> None:
    cache = JsonFileCache(tmp_path / "c.json", ttl_seconds=60)

    assert cache.get("VOO") is None


def test_get_returns_none_once_entry_is_expired(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cache = JsonFileCache(tmp_path / "c.json", ttl_seconds=10)

    monkeypatch.setattr("app.services.cache.time.time", lambda: 1_000.0)
    cache.set("VOO", "tech")

    monkeypatch.setattr("app.services.cache.time.time", lambda: 1_011.0)
    assert cache.get("VOO") is None


def test_ttl_zero_means_entries_never_expire(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cache = JsonFileCache(tmp_path / "c.json", ttl_seconds=0)

    monkeypatch.setattr("app.services.cache.time.time", lambda: 1_000.0)
    cache.set("VOO", "tech")

    monkeypatch.setattr("app.services.cache.time.time", lambda: 9_999_999.0)
    assert cache.get("VOO") == "tech"


def test_get_stale_returns_expired_value_but_none_when_never_cached(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cache = JsonFileCache(tmp_path / "c.json", ttl_seconds=10)

    monkeypatch.setattr("app.services.cache.time.time", lambda: 1_000.0)
    cache.set("VOO", "tech")
    monkeypatch.setattr("app.services.cache.time.time", lambda: 2_000.0)

    assert cache.get("VOO") is None
    assert cache.get_stale("VOO") == "tech"
    assert cache.get_stale("QQQ") is None


def test_corrupt_json_file_is_treated_as_empty_cache(tmp_path: Path) -> None:
    path = tmp_path / "c.json"
    path.write_text("{ not valid json", encoding="utf-8")

    cache = JsonFileCache(path, ttl_seconds=60)

    assert cache.get("VOO") is None
    cache.set("VOO", "tech")
    assert cache.get("VOO") == "tech"


def test_value_persists_across_instances_on_the_same_path(tmp_path: Path) -> None:
    path = tmp_path / "c.json"

    JsonFileCache(path, ttl_seconds=60).set("VOO", "tech")

    assert JsonFileCache(path, ttl_seconds=60).get("VOO") == "tech"


def test_numpy_scalars_survive_the_json_roundtrip(tmp_path: Path) -> None:
    path = tmp_path / "c.json"
    cache = JsonFileCache(path, ttl_seconds=60)

    cache.set("VOO", [{"holding_percent": np.float64(0.075), "etf_price": np.float64(701.8)}])

    reloaded = JsonFileCache(path, ttl_seconds=60).get("VOO")
    assert reloaded == [{"holding_percent": 0.075, "etf_price": 701.8}]
    stored = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(stored["VOO"]["value"][0]["holding_percent"], float)


def test_age_seconds_measures_since_write_and_is_none_when_never_cached(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cache = JsonFileCache(tmp_path / "c.json", ttl_seconds=10)

    monkeypatch.setattr("app.services.cache.time.time", lambda: 1_000.0)
    cache.set("VOO", "tech")
    monkeypatch.setattr("app.services.cache.time.time", lambda: 1_250.0)

    assert cache.age_seconds("VOO") == 250.0
    assert cache.age_seconds("QQQ") is None


def test_a_corrupt_cache_file_starts_empty_with_a_warning(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    path = tmp_path / "c.json"
    path.write_text("{not json", encoding="utf-8")

    with caplog.at_level("WARNING", logger="app.services.cache"):
        cache = JsonFileCache(path, ttl_seconds=60)

    assert cache.get("VOO") is None
    assert "unreadable" in caplog.text


def test_a_missing_cache_file_starts_empty_without_a_warning(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level("WARNING", logger="app.services.cache"):
        JsonFileCache(tmp_path / "missing.json", ttl_seconds=60)

    assert caplog.text == ""


def test_concurrent_sets_keep_every_entry_in_memory_and_on_disk(tmp_path: Path) -> None:
    path = tmp_path / "c.json"
    cache = JsonFileCache(path, ttl_seconds=60)
    keys = [f"ETF{i}" for i in range(40)]
    payload = [{"Symbol": f"S{n}", "holding_percent": 0.01} for n in range(200)]
    errors: list[BaseException] = []

    def write(key: str) -> None:
        try:
            cache.set(key, payload)
        except BaseException as exc:
            errors.append(exc)

    threads = [threading.Thread(target=write, args=(key,)) for key in keys]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    reloaded = JsonFileCache(path, ttl_seconds=60)
    assert errors == []
    assert all(cache.get(key) == payload for key in keys)
    assert all(reloaded.get(key) == payload for key in keys)


def test_a_set_that_cannot_be_written_leaves_no_trace_and_later_sets_still_work(tmp_path: Path) -> None:
    cache = JsonFileCache(tmp_path / "c.json", ttl_seconds=60)

    with pytest.raises(TypeError):
        cache.set("BAD", object())

    assert cache.get("BAD") is None
    cache.set("VOO", "tech")
    assert json.loads((tmp_path / "c.json").read_text(encoding="utf-8"))["VOO"]["value"] == "tech"


def test_a_failed_overwrite_keeps_the_previous_value(tmp_path: Path) -> None:
    cache = JsonFileCache(tmp_path / "c.json", ttl_seconds=60)
    cache.set("VOO", "tech")

    with pytest.raises(TypeError):
        cache.set("VOO", object())

    assert cache.get("VOO") == "tech"
