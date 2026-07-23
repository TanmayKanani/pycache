from __future__ import annotations

import random

import pytest

from pycache import (
    FIFOPolicy,
    LFUPolicy,
    LRUPolicy,
    WindowedLFUPolicy,
    available_policies,
    create_policy,
    register_policy,
    unregister_policy,
)

POLICIES = [FIFOPolicy, LRUPolicy, LFUPolicy, WindowedLFUPolicy]


@pytest.mark.parametrize("factory", POLICIES)
def test_policy_contract(factory) -> None:
    policy = factory()
    assert policy.evict_candidate() is None
    for key in "abc":
        policy.record_insert(key)
    candidate = policy.evict_candidate()
    assert candidate in set(policy)
    assert policy.evict_candidate() == candidate
    policy.record_access("ghost")
    policy.record_removal("ghost")
    policy.record_removal("b")
    assert len(policy) == 2
    policy.clear()
    assert len(policy) == 0


def test_lru_and_fifo_differ_on_access() -> None:
    lru = LRUPolicy[str]()
    fifo = FIFOPolicy[str]()
    for key in "abc":
        lru.record_insert(key)
        fifo.record_insert(key)
    lru.record_access("a")
    fifo.record_access("a")
    assert lru.evict_candidate() == "b"
    assert fifo.evict_candidate() == "a"


def test_lfu_frequency_and_lru_tie_break() -> None:
    policy = LFUPolicy[str]()
    for key in "abc":
        policy.record_insert(key)
    policy.record_access("a")
    policy.record_access("a")
    policy.record_access("b")
    assert list(policy) == ["c", "b", "a"]
    assert policy.frequency_of("a") == 3
    assert policy.frequency_of("missing") == 0


def test_lfu_removing_sole_minimum_advances_in_o1_structure() -> None:
    policy = LFUPolicy[str]()
    policy.record_insert("cold")
    policy.record_insert("hot")
    for _ in range(10):
        policy.record_access("hot")
    policy.record_removal("cold")
    assert policy.evict_candidate() == "hot"


def test_windowed_lfu_decay_preserves_keys_and_tie_order() -> None:
    policy = WindowedLFUPolicy[str](window=4)
    for key in "abcd":
        policy.record_insert(key)
    for key in "abcd":
        policy.record_access(key)
    assert len(policy) == 4
    # All keys decay to the same frequency. Their original recency order must
    # remain intact instead of reverting to dictionary insertion accidents.
    assert list(policy) == ["a", "b", "c", "d"]
    policy.clear()
    assert len(policy) == 0


def test_window_validation() -> None:
    with pytest.raises(ValueError):
        WindowedLFUPolicy(window=0)


def test_registry_lifecycle() -> None:
    name = "test_policy_unique"
    register_policy(name, FIFOPolicy)
    assert isinstance(create_policy(name), FIFOPolicy)
    assert name in available_policies()
    with pytest.raises(ValueError, match="already registered"):
        register_policy(name, FIFOPolicy)
    unregister_policy(name)
    assert name not in available_policies()


def test_registry_rejects_invalid_factories_and_builtin_removal() -> None:
    with pytest.raises(ValueError):
        register_policy("not valid!", FIFOPolicy)
    with pytest.raises(TypeError):
        register_policy("bad_factory", lambda: object())
    with pytest.raises(ValueError):
        unregister_policy("lru")
    with pytest.raises(ValueError, match="unknown policy"):
        create_policy("missing")
    with pytest.raises(ValueError, match="invalid options"):
        create_policy("lru", unsupported=True)


def test_random_lfu_churn_never_orphans_keys() -> None:
    rng = random.Random(2026)
    policy = LFUPolicy[int]()
    live: set[int] = set()
    for _ in range(5_000):
        key = rng.randrange(100)
        action = rng.randrange(3)
        if action == 0:
            policy.record_insert(key)
            live.add(key)
        elif action == 1:
            policy.record_access(key)
        else:
            policy.record_removal(key)
            live.discard(key)
        assert set(policy) == live
        if live:
            assert policy.evict_candidate() in live
        else:
            assert policy.evict_candidate() is None
