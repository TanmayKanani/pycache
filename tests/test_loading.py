from __future__ import annotations

import threading
import time

import pytest

from pycache import Cache, DictStore, StoreReadError


def test_loader_runs_only_on_miss() -> None:
    calls: list[str] = []
    cache: Cache[str, str] = Cache(max_size=2)

    def load(key: str) -> str:
        calls.append(key)
        return key.upper()

    assert cache.get_or_load("a", load) == "A"
    assert cache.get_or_load("a", load) == "A"
    assert calls == ["a"]
    assert cache.stats.loads == 1


def test_single_flight_collapses_stampede() -> None:
    cache: Cache[str, str] = Cache(max_size=2)
    barrier = threading.Barrier(30)
    counter = 0
    counter_lock = threading.Lock()
    results: list[str] = []

    def loader(_: str) -> str:
        nonlocal counter
        with counter_lock:
            counter += 1
        time.sleep(0.03)
        return "loaded"

    def worker() -> None:
        barrier.wait()
        results.append(cache.get_or_load("hot", loader))

    threads = [threading.Thread(target=worker) for _ in range(30)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=3)
        assert not thread.is_alive()

    assert counter == 1
    assert results == ["loaded"] * 30
    assert not cache._load_locks


def test_loader_failure_propagates_and_is_counted() -> None:
    cache: Cache[str, str] = Cache(max_size=2)

    def fail(_: str) -> str:
        raise ValueError("upstream unavailable")

    with pytest.raises(ValueError, match="upstream"):
        cache.get_or_load("a", fail)
    assert cache.stats.load_failures == 1
    assert "a" not in cache


def test_read_through_supports_stored_none() -> None:
    store: DictStore[str, None] = DictStore()
    store.save("none", None)
    cache: Cache[str, None] = Cache(max_size=2, store=store)
    called = False

    def loader(_: str) -> None:
        nonlocal called
        called = True
        return None

    assert cache.get_or_load("none", loader) is None
    assert not called
    assert cache.stats.store_hits == 1


def test_store_miss_falls_back_to_loader() -> None:
    store: DictStore[str, int] = DictStore()
    cache: Cache[str, int] = Cache(max_size=2, store=store)
    assert cache.get_or_load("x", lambda _: 7) == 7
    assert cache.stats.store_misses == 1


def test_store_read_failure_is_wrapped() -> None:
    class BrokenStore(DictStore[str, int]):
        def load(self, key, default=None):
            raise OSError("disk")

    cache: Cache[str, int] = Cache(max_size=2, store=BrokenStore())
    with pytest.raises(StoreReadError) as error:
        cache.get_or_load("a", lambda _: 1)
    assert isinstance(error.value.__cause__, OSError)
