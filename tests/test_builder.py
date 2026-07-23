from __future__ import annotations

import pytest

from pycache import CacheBuilder, DictStore, LFUPolicy, RemovalCause


def test_builder_configures_cache(clock) -> None:
    events: list[tuple[str, RemovalCause]] = []
    store: DictStore[str, int] = DictStore()
    cache = (
        CacheBuilder[str, int]()
        .max_size(2)
        .policy("wlfu", window=10)
        .ttl(5)
        .store(store)
        .concurrency(stripes=3, read_buffer_capacity=8)
        .clock(clock)
        .on_removal(lambda key, value, cause: events.append((key, cause)))
        .build()
    )
    assert cache.max_size == 2
    assert cache.policy_name == "WINDOWEDLFU"
    assert cache.stripe_count == 4
    cache.put("a", 1)
    assert store.load("a") == 1
    cache.put("b", 2)
    cache.put("c", 3)
    assert events[0][1] is RemovalCause.EVICTED


def test_builder_accepts_policy_instance() -> None:
    cache = CacheBuilder[str, int]().policy(LFUPolicy()).build()
    assert cache.policy_name == "LFU"


def test_builder_is_single_use() -> None:
    builder = CacheBuilder[str, int]()
    builder.build()
    with pytest.raises(RuntimeError, match="single-use"):
        builder.build()


def test_builder_rejects_options_with_instance() -> None:
    with pytest.raises(ValueError):
        CacheBuilder[str, int]().policy(LFUPolicy(), window=10)
