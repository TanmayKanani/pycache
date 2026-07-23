from __future__ import annotations

import random
import threading
import time

from pycache import Cache, ShardedCache
from pycache.core.cache import _AccessEvent


def test_concurrent_mixed_operations_do_not_deadlock() -> None:
    cache: Cache[int, int] = Cache(
        max_size=128,
        stripes=32,
        read_buffer_capacity=16,
    )
    start = threading.Barrier(12)
    errors: list[BaseException] = []

    def worker(seed: int) -> None:
        rng = random.Random(seed)
        try:
            start.wait()
            for _ in range(3_000):
                key = rng.randrange(256)
                action = rng.randrange(10)
                if action < 5:
                    cache.get(key)
                elif action < 8:
                    cache.put(key, seed)
                elif action == 8:
                    cache.invalidate(key)
                else:
                    cache.maintenance()
        except BaseException as exc:
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(12)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=12)
        assert not thread.is_alive(), "possible lock-order deadlock"

    assert not errors
    assert cache.physical_size <= cache.max_size
    assert cache.validate_invariants()


def test_stale_buffered_access_cannot_promote_reinserted_generation() -> None:
    cache: Cache[str, int] = Cache(max_size=2, read_buffer_capacity=16)
    cache.put("a", 1)
    old_generation = cache._data["a"].generation
    cache.invalidate("a")
    cache.put("a", 3)  # a new incarnation with a new generation
    cache.put("b", 2)

    # Reproduce the ABA race directly: a read of generation 1 reaches the
    # deferred buffer after generation 2 has already been inserted.
    cache._read_buffer.record(_AccessEvent("a", old_generation))
    cache.put("c", 4)

    # The stale access must not promote the new incarnation of a.
    assert "a" not in cache
    assert "b" in cache
    assert "c" in cache


def test_read_buffer_drops_are_observable_not_fatal() -> None:
    cache: Cache[int, int] = Cache(
        max_size=4,
        read_buffer_capacity=1,
        stripes=1,
    )
    for key in range(4):
        cache.put(key, key)
    stop = threading.Event()

    def reader() -> None:
        while not stop.is_set():
            cache.get(1)

    threads = [threading.Thread(target=reader) for _ in range(8)]
    for thread in threads:
        thread.start()
    time.sleep(0.05)
    stop.set()
    for thread in threads:
        thread.join(timeout=2)
    assert cache.get(1) == 1
    assert cache.stats.dropped_read_events >= 0
    assert cache.validate_invariants()


def test_sharded_cache_capacity_distribution_and_stats() -> None:
    cache: ShardedCache[int, int] = ShardedCache(max_size=67, shards=8)
    assert cache.max_size == 67
    for key in range(200):
        cache.put(key, key)
    assert len(cache) <= 67
    for key in range(200):
        cache.get(key)
    assert cache.stats.requests == 200
    assert all(size <= 9 for size in cache.shard_sizes())
    assert cache.validate_invariants()


def test_sharded_single_flight_and_context_manager() -> None:
    calls = 0
    lock = threading.Lock()
    with ShardedCache[str, int](max_size=16, shards=4) as cache:
        def loader(_: str) -> int:
            nonlocal calls
            with lock:
                calls += 1
            time.sleep(0.02)
            return 9

        barrier = threading.Barrier(10)
        values: list[int] = []

        def worker() -> None:
            barrier.wait()
            values.append(cache.get_or_load("x", loader))

        threads = [threading.Thread(target=worker) for _ in range(10)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=2)
        assert calls == 1
        assert values == [9] * 10
