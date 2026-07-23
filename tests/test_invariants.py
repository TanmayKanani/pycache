from __future__ import annotations

import random

import pytest

from pycache import Cache, CacheInvariantError, LRUPolicy


def test_random_operation_model_preserves_invariants(clock) -> None:
    rng = random.Random(42)
    cache: Cache[int, int] = Cache(max_size=25, ttl=10, clock=clock)

    for step in range(5_000):
        key = rng.randrange(100)
        action = rng.randrange(8)
        if action < 3:
            cache.put(key, step, ttl=None if action == 0 else 10)
        elif action < 6:
            cache.get(key)
        elif action == 6:
            cache.invalidate(key)
        else:
            clock.advance(0.1)
            if step % 10 == 0:
                cache.purge_expired()
        assert cache.physical_size <= cache.max_size
        if step % 100 == 0:
            assert cache.validate_invariants()


def test_validate_detects_orphaned_policy_key() -> None:
    policy = LRUPolicy[str]()
    cache: Cache[str, int] = Cache(max_size=2, policy=policy)
    cache.put("a", 1)
    policy.record_insert("ghost")
    with pytest.raises(CacheInvariantError, match="mismatch"):
        cache.validate_invariants()
