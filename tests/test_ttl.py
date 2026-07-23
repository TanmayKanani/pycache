from __future__ import annotations

from pycache import Cache, RemovalCause


def test_default_and_per_entry_ttl(clock) -> None:
    cache: Cache[str, int] = Cache(max_size=10, ttl=10, clock=clock)
    cache.put("default", 1)
    cache.put("short", 2, ttl=2)
    cache.put("forever", 3, ttl=None)
    clock.advance(3)
    assert cache.get("short") is None
    assert cache.get("default") == 1
    assert cache.get("forever") == 3
    assert cache.stats.expirations == 1


def test_expiration_is_counted_once(clock) -> None:
    cache: Cache[str, int] = Cache(max_size=2, ttl=1, clock=clock)
    cache.put("a", 1)
    clock.advance(2)
    assert cache.get("a") is None
    assert cache.get("a") is None
    assert cache.stats.expirations == 1


def test_purge_expired_and_listener(clock) -> None:
    events: list[RemovalCause] = []

    class Listener:
        def on_removal(self, key, value, cause) -> None:
            events.append(cause)

    cache: Cache[int, int] = Cache(
        max_size=10,
        ttl=1,
        clock=clock,
        listeners=[Listener()],
    )
    for i in range(5):
        cache.put(i, i)
    clock.advance(2)
    assert cache.purge_expired() == 5
    assert cache.physical_size == 0
    assert events == [RemovalCause.EXPIRED] * 5


def test_expired_candidate_is_not_counted_as_eviction(clock) -> None:
    cache: Cache[str, int] = Cache(max_size=1, ttl=1, clock=clock)
    cache.put("old", 1)
    clock.advance(2)
    cache.put("new", 2)
    assert cache.stats.expirations == 1
    assert cache.stats.evictions == 0


def test_touch_refreshes_or_disables_ttl(clock) -> None:
    cache: Cache[str, int] = Cache(max_size=2, ttl=2, clock=clock)
    cache.put("a", 1)
    clock.advance(1)
    assert cache.touch("a", 5)
    clock.advance(3)
    assert cache.get("a") == 1
    assert cache.touch("a", None)
    clock.advance(100)
    assert cache.get("a") == 1
    assert not cache.touch("missing", 1)


def test_remaining_ttl(clock) -> None:
    cache: Cache[str, int] = Cache(max_size=2, clock=clock)
    cache.put("a", 1, ttl=5)
    assert cache.remaining_ttl("a") == 5
    clock.advance(2)
    assert cache.remaining_ttl("a") == 3
    cache.put("forever", 2)
    assert cache.remaining_ttl("forever") is None
