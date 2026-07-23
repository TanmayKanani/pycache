from __future__ import annotations

import threading

import pytest

from pycache import (
    Cache,
    DictStore,
    JsonSerializer,
    SQLiteStore,
    StoreClosedError,
    StoreWriteError,
)
from pycache._sentinel import MISSING


def test_dict_store_distinguishes_missing_from_none() -> None:
    store: DictStore[str, object] = DictStore()
    store.save("none", None)
    assert store.load("none", MISSING) is None
    assert store.load("missing", MISSING) is MISSING
    store.delete("none")
    assert store.load("none", MISSING) is MISSING


def test_dict_store_close() -> None:
    store: DictStore[str, int] = DictStore()
    store.close()
    with pytest.raises(StoreClosedError):
        store.load("a")


def test_sqlite_round_trip_and_none(tmp_path) -> None:
    path = tmp_path / "cache.db"
    store: SQLiteStore[str, object] = SQLiteStore(path)
    store.save("data", {"nested": [1, 2]})
    store.save("none", None)
    assert store.load("data") == {"nested": [1, 2]}
    assert store.load("none", MISSING) is None
    store.delete("data")
    assert store.load("data", MISSING) is MISSING
    store.close()
    with pytest.raises(StoreClosedError):
        store.load("none")


def test_sqlite_json_serializer(tmp_path) -> None:
    serializer = JsonSerializer()
    store: SQLiteStore[str, dict[str, int]] = SQLiteStore(
        tmp_path / "json.db",
        key_serializer=serializer,
        value_serializer=serializer,
    )
    store.save("a", {"x": 1})
    assert store.load("a") == {"x": 1}
    store.close()


def test_sqlite_rejects_bad_config() -> None:
    with pytest.raises(ValueError):
        SQLiteStore(table="bad-name")
    with pytest.raises(ValueError):
        SQLiteStore(timeout=0)


def test_sqlite_handles_multiple_threads(tmp_path) -> None:
    store: SQLiteStore[int, int] = SQLiteStore(tmp_path / "threaded.db")

    def worker(start: int) -> None:
        for key in range(start, start + 50):
            store.save(key, key * 2)
            assert store.load(key) == key * 2

    threads = [threading.Thread(target=worker, args=(i * 50,)) for i in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=5)
        assert not thread.is_alive()
    for key in range(200):
        assert store.load(key) == key * 2
    store.close()


def test_write_through_store_before_memory_and_read_through() -> None:
    store: DictStore[str, int] = DictStore()
    cache: Cache[str, int] = Cache(
        max_size=2,
        store=store,
        write_through=True,
    )
    cache.put("a", 1)
    assert store.load("a") == 1
    cache.clear()  # memory only
    assert cache.get_or_load("a", lambda _: -1) == 1
    assert cache.stats.store_hits == 1


def test_failed_write_through_does_not_mutate_memory() -> None:
    class Broken(DictStore[str, int]):
        def save(self, key: str, value: int) -> None:
            raise OSError("disk full")

    cache: Cache[str, int] = Cache(
        max_size=2,
        store=Broken(),
        write_through=True,
    )
    with pytest.raises(StoreWriteError):
        cache.put("a", 1)
    assert "a" not in cache
    assert cache.stats.store_write_failures == 1


def test_failed_delete_keeps_memory_value() -> None:
    class DeleteBroken(DictStore[str, int]):
        def delete(self, key: str) -> None:
            raise OSError("disk")

    store = DeleteBroken()
    cache: Cache[str, int] = Cache(
        max_size=2,
        store=store,
        write_through=True,
    )
    cache.put("a", 1)
    with pytest.raises(StoreWriteError):
        cache.invalidate("a")
    assert cache.get("a") == 1
