"""Bounded concurrency primitives used by PyCache."""

from __future__ import annotations

import threading
from collections.abc import Hashable, Iterator
from contextlib import contextmanager
from typing import Generic, TypeVar

T = TypeVar("T")


class StripedLock:
    """A fixed power-of-two array of re-entrant locks."""

    __slots__ = ("_count", "_locks", "_mask")

    def __init__(self, stripes: int = 16) -> None:
        if stripes <= 0:
            raise ValueError("stripes must be positive")
        count = 1
        while count < stripes:
            count <<= 1
        self._count = count
        self._mask = count - 1
        self._locks = tuple(threading.RLock() for _ in range(count))

    def index_for(self, key: Hashable) -> int:
        return hash(key) & self._mask

    def lock_for(self, key: Hashable) -> threading.RLock:
        return self._locks[self.index_for(key)]

    @contextmanager
    def held_all(self) -> Iterator[None]:
        acquired: list[threading.RLock] = []
        try:
            for lock in self._locks:
                lock.acquire()
                acquired.append(lock)
            yield
        finally:
            for lock in reversed(acquired):
                lock.release()

    @property
    def stripe_count(self) -> int:
        return self._count

    def __len__(self) -> int:
        return self._count

    def __repr__(self) -> str:
        return f"StripedLock(stripes={self._count})"


class ReadBuffer(Generic[T]):
    """Bounded striped buffer for deferred policy-access events.

    Writers drain this structure under the global maintenance lock. Readers
    never block: an event is dropped when its thread stripe is contended or
    full. Dropping affects eviction precision, not cache correctness.
    """

    __slots__ = ("_buffers", "_capacity", "_locks", "_mask")

    def __init__(self, *, stripes: int = 8, capacity: int = 64) -> None:
        if stripes <= 0:
            raise ValueError("stripes must be positive")
        if capacity <= 0:
            raise ValueError("capacity must be positive")
        count = 1
        while count < stripes:
            count <<= 1
        self._mask = count - 1
        self._capacity = capacity
        self._buffers: list[list[T]] = [[] for _ in range(count)]
        self._locks = tuple(threading.Lock() for _ in range(count))

    def _index(self) -> int:
        # Thread-based striping avoids routing every access to a hot key into
        # one buffer lock.
        return hash(threading.get_ident()) & self._mask

    def record(self, event: T) -> bool:
        index = self._index()
        lock = self._locks[index]
        if not lock.acquire(blocking=False):
            return False
        try:
            buffer = self._buffers[index]
            if len(buffer) >= self._capacity:
                return False
            buffer.append(event)
            return True
        finally:
            lock.release()

    def drain(self) -> list[T]:
        events: list[T] = []
        for index, lock in enumerate(self._locks):
            with lock:
                buffer = self._buffers[index]
                events.extend(buffer)
                buffer.clear()
        return events

    def clear(self) -> None:
        for index, lock in enumerate(self._locks):
            with lock:
                self._buffers[index].clear()

    def pending(self) -> int:
        total = 0
        for index, lock in enumerate(self._locks):
            with lock:
                total += len(self._buffers[index])
        return total

    @property
    def capacity_per_stripe(self) -> int:
        return self._capacity
