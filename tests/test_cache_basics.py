from __future__ import annotations

import pytest

from pycache import (
    Cache,
    CacheClosedError,
    FIFOPolicy,
    LFUPolicy,
    RemovalCause,
)


def test_put_get_and_mapping_protocol() -> None:
    cache: Cache[str, int] = Cache(max_size=3)
    cache["a"] = 1
    assert cache["a"] == 1
    assert cache.get("missing") is None
    assert cache.get("missing", -1) == -1
    assert "a" in cache
    del cache["a"]
    assert "a" not in cache
    with pytest.raises(KeyError):
        _ = cache["a"]
    with pytest.raises(KeyError):
        del cache["a"]


def test_cached_none_is_a_real_hit() -> None:
    cache: Cache[str, None] = Cache(max_size=2)
    cache.put("none", None)
    assert cache.get("none", "fallback") is None
    assert cache.stats.hits == 1


def test_overwrite_is_replacement_without_growth() -> None:
    events: list[tuple[str, int, RemovalCause]] = []
    cache: Cache[str, int] = Cache(max_size=2)
    class Listener:
        def on_removal(
            self, key: str, value: int, cause: RemovalCause
        ) -> None:
            events.append((key, value, cause))

    cache.add_listener(Listener())
    cache.put("a", 1)
    cache.put("a", 2)
    assert cache.get("a") == 2
    assert cache.physical_size == 1
    assert events == [("a", 1, RemovalCause.REPLACED)]


def test_lru_evicts_oldest_not_hot_key() -> None:
    cache: Cache[str, int] = Cache(max_size=3)
    for key in "abc":
        cache.put(key, 1)
    assert cache.get("a") == 1
    cache.put("d", 1)
    assert "a" in cache
    assert "b" not in cache
    assert cache.stats.evictions == 1


def test_fifo_and_lfu_are_selectable() -> None:
    fifo: Cache[str, int] = Cache(max_size=2, policy=FIFOPolicy())
    fifo.put("a", 1)
    fifo.put("b", 2)
    fifo.get("a")
    fifo.put("c", 3)
    assert "a" not in fifo

    lfu: Cache[str, int] = Cache(max_size=2, policy=LFUPolicy())
    lfu.put("a", 1)
    lfu.put("b", 2)
    lfu.get("a")
    lfu.maintenance()
    lfu.put("c", 3)
    assert "a" in lfu
    assert "b" not in lfu


def test_bulk_operations_peek_clear_and_resize() -> None:
    cache: Cache[str, int] = Cache(max_size=5)
    cache.put_many({"a": 1, "b": 2, "c": 3})
    before = cache.stats
    assert cache.peek("a") == 1
    assert cache.stats == before
    assert cache.get_many(["a", "x", "c"]) == {"a": 1, "c": 3}
    evicted = cache.resize(2)
    assert evicted == 1
    assert len(cache) == 2
    assert cache.clear() == 2
    assert len(cache) == 0


def test_configuration_validation() -> None:
    with pytest.raises(ValueError):
        Cache(max_size=0)
    with pytest.raises(ValueError):
        Cache(max_size=1, ttl=0)
    with pytest.raises(ValueError):
        Cache(max_size=1, stripes=0)
    with pytest.raises(ValueError):
        Cache(max_size=1, read_buffer_capacity=0)
    with pytest.raises(ValueError):
        Cache(max_size=1, write_through=True)

    cache: Cache[str, int] = Cache(max_size=1)
    with pytest.raises(ValueError):
        cache.put("a", 1, ttl=-1)
    with pytest.raises(ValueError):
        cache.resize(0)


def test_close_is_idempotent_and_rejects_operations() -> None:
    cache: Cache[str, int] = Cache(max_size=2)
    cache.close()
    cache.close()
    assert cache.closed
    with pytest.raises(CacheClosedError):
        cache.get("a")
    with pytest.raises(CacheClosedError):
        cache.put("a", 1)


def test_context_manager_closes_cache() -> None:
    with Cache[str, int](max_size=2) as cache:
        cache.put("a", 1)
    assert cache.closed


def test_listener_failure_is_isolated() -> None:
    class Broken:
        def on_removal(self, key: str, value: int, cause: RemovalCause) -> None:
            raise RuntimeError("boom")

    cache: Cache[str, int] = Cache(max_size=1, listeners=[Broken()])
    cache.put("a", 1)
    cache.put("b", 2)
    assert cache.get("b") == 2
    assert cache.stats.listener_failures == 1


def test_listener_can_reenter_without_deadlock() -> None:
    cache: Cache[str, int] = Cache(max_size=1)
    seen: list[str] = []

    class Reentrant:
        def on_removal(self, key: str, value: int, cause: RemovalCause) -> None:
            seen.append(key)
            cache.peek("b")

    cache.add_listener(Reentrant())
    cache.put("a", 1)
    cache.put("b", 2)
    assert seen == ["a"]
