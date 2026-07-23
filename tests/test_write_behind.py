from __future__ import annotations

import threading
import time

import pytest

from pycache import DictStore, StoreClosedError, WriteBehindStore


def test_coalesces_repeated_writes() -> None:
    class CountingStore(DictStore[str, int]):
        def __init__(self) -> None:
            super().__init__()
            self.saves = 0

        def save(self, key: str, value: int) -> None:
            self.saves += 1
            super().save(key, value)

    inner = CountingStore()
    store = WriteBehindStore(inner, flush_interval=60)
    for value in range(100):
        store.save("hot", value)
    assert store.flush(timeout=2)
    assert inner.load("hot") == 99
    assert inner.saves == 1
    store.close()


def test_delete_after_save_wins_and_is_visible_before_flush() -> None:
    inner: DictStore[str, str] = DictStore()
    inner.save("a", "old")
    store = WriteBehindStore(inner, flush_interval=60)
    store.save("a", "new")
    store.delete("a")
    assert store.load("a") is None
    assert store.flush(timeout=2)
    assert inner.load("a") is None
    store.close()


def test_flush_waits_for_inflight_batch() -> None:
    started = threading.Event()
    release = threading.Event()

    class SlowStore(DictStore[str, int]):
        def save(self, key: str, value: int) -> None:
            started.set()
            release.wait(timeout=2)
            super().save(key, value)

    inner = SlowStore()
    store = WriteBehindStore(inner, flush_interval=0.01)
    store.save("a", 1)
    assert started.wait(timeout=1)
    assert not store.flush(timeout=0.05)
    release.set()
    assert store.flush(timeout=1)
    assert inner.load("a") == 1
    store.close()


def test_transient_failure_requeues() -> None:
    class FlakyStore(DictStore[str, int]):
        def __init__(self) -> None:
            super().__init__()
            self.attempts = 0

        def save(self, key: str, value: int) -> None:
            self.attempts += 1
            if self.attempts <= 2:
                raise OSError("temporary")
            super().save(key, value)

    inner = FlakyStore()
    store = WriteBehindStore(
        inner,
        flush_interval=0.01,
        retry_backoff=0.01,
    )
    store.save("a", 1)
    assert store.flush(timeout=2)
    assert inner.load("a") == 1
    assert store.flush_errors == 2
    assert isinstance(store.last_error, OSError)
    store.close()


def test_backpressure_never_drops_new_keys() -> None:
    inner: DictStore[int, int] = DictStore()
    store = WriteBehindStore(
        inner,
        flush_interval=0.005,
        max_batch=2,
        max_pending=4,
    )
    for key in range(50):
        store.save(key, key)
    assert store.flush(timeout=3)
    assert len(inner) == 50
    store.close()


def test_close_flushes_and_rejects_more_writes() -> None:
    inner: DictStore[int, int] = DictStore()
    store = WriteBehindStore(inner, flush_interval=60)
    for key in range(20):
        store.save(key, key)
    store.close()
    assert len(inner) == 20
    assert not store.worker_alive
    with pytest.raises(StoreClosedError):
        store.save(21, 21)


def test_config_validation() -> None:
    for kwargs in (
        {"flush_interval": 0},
        {"max_batch": 0},
        {"max_pending": 0},
        {"retry_backoff": -1},
    ):
        with pytest.raises(ValueError):
            WriteBehindStore(DictStore(), **kwargs)


def test_flush_timeout_validation() -> None:
    store = WriteBehindStore(DictStore(), flush_interval=0.01)
    with pytest.raises(ValueError):
        store.flush(timeout=-1)
    store.close()
