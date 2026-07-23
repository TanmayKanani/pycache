"""Thread-safe cache facade and coordination layer.

Lock ordering is a hard invariant: maintenance lock first, then a key stripe.
Readers take only a stripe and defer policy access events through ReadBuffer.
No listener callback executes while a cache lock is held.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Hashable, Iterator, Sequence
from dataclasses import dataclass
from typing import Any, Generic, TypeVar, overload

from .._sentinel import MISSING
from ..concurrency.striped import ReadBuffer, StripedLock
from ..exceptions import (
    CacheClosedError,
    CacheInvariantError,
    StoreReadError,
    StoreWriteError,
)
from ..listeners import RemovalCause, RemovalEvent, RemovalListener
from ..policies import EvictionPolicy, LRUPolicy
from ..stores import BackingStore, NullStore
from .entry import CacheEntry
from .stats import CacheStats, StatsSnapshot

K = TypeVar("K", bound=Hashable)
V = TypeVar("V")
T = TypeVar("T")


@dataclass(frozen=True, slots=True)
class _AccessEvent(Generic[K]):
    key: K
    generation: int


class Cache(Generic[K, V]):
    """A bounded in-memory cache with pluggable policy and persistence.

    ``write_through=True`` gives synchronous store-before-memory semantics.
    That makes failed store writes leave the in-memory value unchanged, at the
    cost of serializing writes behind store latency. Wrap the store in
    ``WriteBehindStore`` when lower write latency is preferable to immediate
    durability.
    """

    def __init__(
        self,
        max_size: int = 1024,
        *,
        policy: EvictionPolicy[K] | None = None,
        ttl: float | None = None,
        store: BackingStore[K, V] | None = None,
        write_through: bool = False,
        listeners: Sequence[RemovalListener[K, V]] = (),
        stats: CacheStats | None = None,
        stripes: int = 16,
        read_buffer_capacity: int = 64,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._validate_size(max_size)
        self._validate_ttl(ttl)
        if stripes <= 0:
            raise ValueError("stripes must be positive")
        if read_buffer_capacity <= 0:
            raise ValueError("read_buffer_capacity must be positive")
        if write_through and store is None:
            raise ValueError("write_through requires a backing store")

        self._max_size = max_size
        self._policy: EvictionPolicy[K] = policy if policy is not None else LRUPolicy()
        self._default_ttl = ttl
        self._has_store = store is not None
        self._store: BackingStore[K, V] = store if store is not None else NullStore()
        self._write_through = write_through
        self._stats = stats or CacheStats()
        self._clock = clock

        self._data: dict[K, CacheEntry[V]] = {}
        self._locks = StripedLock(stripes)
        self._maintenance = threading.RLock()
        self._read_buffer: ReadBuffer[_AccessEvent[K]] = ReadBuffer(
            stripes=min(8, self._locks.stripe_count),
            capacity=read_buffer_capacity,
        )
        self._pending_expiry: set[K] = set()
        self._pending_expiry_lock = threading.Lock()
        self._pending_expiry_event = threading.Event()

        self._listeners: list[RemovalListener[K, V]] = list(listeners)
        self._listener_lock = threading.Lock()

        self._load_locks: dict[K, threading.Lock] = {}
        self._load_waiters: dict[K, int] = {}
        self._load_guard = threading.Lock()

        self._generation = 0
        self._closed = threading.Event()

    # ------------------------------------------------------------------
    # Validation and lifecycle

    @staticmethod
    def _validate_size(size: int) -> None:
        if size <= 0:
            raise ValueError("max_size must be positive")

    @staticmethod
    def _validate_ttl(ttl: float | None) -> None:
        if ttl is not None and ttl <= 0:
            raise ValueError("ttl must be positive or None")

    def _ensure_open(self) -> None:
        if self._closed.is_set():
            raise CacheClosedError("cache is closed")

    def close(self) -> None:
        if self._closed.is_set():
            return
        with self._maintenance:
            if self._closed.is_set():
                return
            self._closed.set()
            self._store.close()

    @property
    def closed(self) -> bool:
        return self._closed.is_set()

    def __enter__(self) -> "Cache[K, V]":
        self._ensure_open()
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # ------------------------------------------------------------------
    # Read path

    @overload
    def get(self, key: K) -> V | None: ...

    @overload
    def get(self, key: K, default: T) -> V | T: ...

    def get(self, key: K, default: Any = None) -> Any:
        self._ensure_open()
        now = self._clock()
        expired = False
        with self._locks.lock_for(key):
            entry = self._data.get(key)
            if entry is None:
                self._stats.record_miss()
                return default
            if entry.is_expired(now):
                expired = True
            else:
                value = entry.value
                generation = entry.generation

        if expired:
            self._queue_expiry(key)
            self._stats.record_miss()
            self._maybe_maintain()
            return default

        self._stats.record_hit()
        accepted = self._read_buffer.record(_AccessEvent(key, generation))
        if not accepted:
            self._stats.record_dropped_read_event()
        if not accepted or self._pending_expiry_event.is_set():
            self._maybe_maintain()
        return value

    @overload
    def peek(self, key: K) -> V | None: ...

    @overload
    def peek(self, key: K, default: T) -> V | T: ...

    def peek(self, key: K, default: Any = None) -> Any:
        """Read without changing statistics or policy recency."""
        self._ensure_open()
        now = self._clock()
        with self._locks.lock_for(key):
            entry = self._data.get(key)
            if entry is None:
                return default
            if entry.is_expired(now):
                self._queue_expiry(key)
                expired = True
            else:
                return entry.value
        if expired:
            self._maybe_maintain()
        return default

    def get_many(self, keys: Sequence[K]) -> dict[K, V]:
        result: dict[K, V] = {}
        for key in keys:
            value = self.get(key, MISSING)
            if value is not MISSING:
                result[key] = value
        return result

    def _queue_expiry(self, key: K) -> None:
        with self._pending_expiry_lock:
            self._pending_expiry.add(key)
            self._pending_expiry_event.set()

    def _maybe_maintain(self) -> None:
        if not self._maintenance.acquire(blocking=False):
            return
        events: list[RemovalEvent[K, V]] = []
        try:
            events.extend(self._drain_locked())
        finally:
            self._maintenance.release()
        self._dispatch(events)

    def maintenance(self) -> int:
        """Replay deferred reads and reclaim observed expirations."""
        self._ensure_open()
        with self._maintenance:
            events = self._drain_locked()
        self._dispatch(events)
        return len(events)

    def _drain_locked(self) -> list[RemovalEvent[K, V]]:
        """Caller holds the maintenance lock."""
        events: list[RemovalEvent[K, V]] = []
        now = self._clock()

        with self._pending_expiry_lock:
            expired_keys = self._pending_expiry
            self._pending_expiry = set()
            self._pending_expiry_event.clear()

        for key in expired_keys:
            with self._locks.lock_for(key):
                entry = self._data.get(key)
                if entry is not None and entry.is_expired(now):
                    events.append(
                        self._remove_locked(key, entry, RemovalCause.EXPIRED)
                    )
                    self._stats.record_expiration()

        for access in self._read_buffer.drain():
            with self._locks.lock_for(access.key):
                entry = self._data.get(access.key)
                if entry is None or entry.generation != access.generation:
                    continue
                if entry.is_expired(now):
                    events.append(
                        self._remove_locked(
                            access.key,
                            entry,
                            RemovalCause.EXPIRED,
                        )
                    )
                    self._stats.record_expiration()
                    continue
                self._policy.record_access(access.key)
        return events

    # ------------------------------------------------------------------
    # Loading and single-flight

    def get_or_load(
        self,
        key: K,
        loader: Callable[[K], V],
        *,
        ttl: float | None | Any = MISSING,
    ) -> V:
        self._ensure_open()
        if ttl is not MISSING:
            self._validate_ttl(ttl)

        current = self.get(key, MISSING)
        if current is not MISSING:
            return current

        key_lock = self._acquire_load_lock(key)
        try:
            with key_lock:
                self._ensure_open()
                current = self.get(key, MISSING)
                if current is not MISSING:
                    return current

                if self._has_store:
                    try:
                        stored = self._store.load(key, MISSING)
                    except Exception as exc:
                        raise StoreReadError(
                            f"backing-store read failed for key {key!r}"
                        ) from exc
                    if stored is not MISSING:
                        self._stats.record_store_hit()
                        self._put(key, stored, ttl=ttl, persist=False)
                        return stored
                    self._stats.record_store_miss()

                started = self._clock()
                try:
                    value = loader(key)
                except Exception:
                    self._stats.record_load(
                        max(0.0, self._clock() - started),
                        failed=True,
                    )
                    raise
                self._stats.record_load(max(0.0, self._clock() - started))
                self._put(key, value, ttl=ttl, persist=True)
                return value
        finally:
            self._release_load_lock(key)

    def _acquire_load_lock(self, key: K) -> threading.Lock:
        with self._load_guard:
            lock = self._load_locks.get(key)
            if lock is None:
                lock = threading.Lock()
                self._load_locks[key] = lock
            self._load_waiters[key] = self._load_waiters.get(key, 0) + 1
            return lock

    def _release_load_lock(self, key: K) -> None:
        with self._load_guard:
            remaining = self._load_waiters.get(key, 1) - 1
            if remaining <= 0:
                self._load_waiters.pop(key, None)
                self._load_locks.pop(key, None)
            else:
                self._load_waiters[key] = remaining

    # ------------------------------------------------------------------
    # Write path

    def put(self, key: K, value: V, *, ttl: float | None | Any = MISSING) -> None:
        self._put(key, value, ttl=ttl, persist=True)

    def put_many(
        self,
        values: dict[K, V],
        *,
        ttl: float | None | Any = MISSING,
    ) -> None:
        for key, value in values.items():
            self.put(key, value, ttl=ttl)

    def _put(
        self,
        key: K,
        value: V,
        *,
        ttl: float | None | Any,
        persist: bool,
    ) -> None:
        self._ensure_open()
        effective_ttl = self._default_ttl if ttl is MISSING else ttl
        self._validate_ttl(effective_ttl)
        events: list[RemovalEvent[K, V]] = []
        try:
            with self._maintenance:
                events.extend(self._drain_locked())
                with self._locks.lock_for(key):
                    existing = self._data.get(key)
                    if persist and self._write_through:
                        self._save_to_store(key, value)
                    if existing is None:
                        while len(self._data) >= self._max_size:
                            events.append(self._evict_one_locked())
                    self._generation += 1
                    self._data[key] = CacheEntry.create(
                        value,
                        now=self._clock(),
                        ttl=effective_ttl,
                        generation=self._generation,
                    )
                    if existing is None:
                        self._policy.record_insert(key)
                    else:
                        self._policy.record_access(key)
                        events.append(
                            RemovalEvent(key, existing.value, RemovalCause.REPLACED)
                        )
        finally:
            self._dispatch(events)

    def _save_to_store(self, key: K, value: V) -> None:
        try:
            self._store.save(key, value)
        except Exception as exc:
            self._stats.record_store_write_failure()
            raise StoreWriteError(
                f"backing-store save failed for key {key!r}"
            ) from exc

    def invalidate(self, key: K) -> bool:
        self._ensure_open()
        events: list[RemovalEvent[K, V]] = []
        removed = False
        try:
            with self._maintenance:
                events.extend(self._drain_locked())
                with self._locks.lock_for(key):
                    entry = self._data.get(key)
                    if entry is None:
                        return False
                    if self._write_through:
                        try:
                            self._store.delete(key)
                        except Exception as exc:
                            self._stats.record_store_write_failure()
                            raise StoreWriteError(
                                f"backing-store delete failed for key {key!r}"
                            ) from exc
                    events.append(
                        self._remove_locked(key, entry, RemovalCause.EXPLICIT)
                    )
                    removed = True
        finally:
            self._dispatch(events)
        return removed

    def clear(self) -> int:
        """Clear the in-memory tier without deleting backing-store values."""
        self._ensure_open()
        with self._maintenance:
            self._read_buffer.clear()
            with self._pending_expiry_lock:
                self._pending_expiry.clear()
                self._pending_expiry_event.clear()
            with self._locks.held_all():
                events = [
                    RemovalEvent(key, entry.value, RemovalCause.CLEARED)
                    for key, entry in self._data.items()
                ]
                self._data.clear()
                self._policy.clear()
        self._dispatch(events)
        return len(events)

    def touch(self, key: K, ttl: float | None) -> bool:
        """Refresh a live entry's TTL without changing its value."""
        self._ensure_open()
        self._validate_ttl(ttl)
        events: list[RemovalEvent[K, V]] = []
        touched = False
        try:
            with self._maintenance:
                events.extend(self._drain_locked())
                with self._locks.lock_for(key):
                    entry = self._data.get(key)
                    if entry is None:
                        return False
                    now = self._clock()
                    if entry.is_expired(now):
                        events.append(
                            self._remove_locked(key, entry, RemovalCause.EXPIRED)
                        )
                        self._stats.record_expiration()
                        return False
                    entry.expires_at = None if ttl is None else now + ttl
                    touched = True
        finally:
            self._dispatch(events)
        return touched

    def resize(self, max_size: int) -> int:
        """Change capacity and evict immediately when shrinking."""
        self._ensure_open()
        self._validate_size(max_size)
        events: list[RemovalEvent[K, V]] = []
        try:
            with self._maintenance:
                events.extend(self._drain_locked())
                self._max_size = max_size
                while len(self._data) > self._max_size:
                    events.append(self._evict_one_locked())
        finally:
            self._dispatch(events)
        return sum(event.cause is RemovalCause.EVICTED for event in events)

    def _evict_one_locked(self) -> RemovalEvent[K, V]:
        victim = self._policy.evict_candidate()
        if victim is None:
            raise CacheInvariantError(
                "policy returned no victim while the entry map was full"
            )
        with self._locks.lock_for(victim):
            entry = self._data.get(victim)
            if entry is None:
                self._policy.record_removal(victim)
                raise CacheInvariantError(
                    f"policy tracked missing key {victim!r}"
                )
            if entry.is_expired(self._clock()):
                event = self._remove_locked(victim, entry, RemovalCause.EXPIRED)
                self._stats.record_expiration()
            else:
                event = self._remove_locked(victim, entry, RemovalCause.EVICTED)
                self._stats.record_eviction()
            return event

    def _remove_locked(
        self,
        key: K,
        entry: CacheEntry[V],
        cause: RemovalCause,
    ) -> RemovalEvent[K, V]:
        self._data.pop(key, None)
        self._policy.record_removal(key)
        return RemovalEvent(key, entry.value, cause)

    def purge_expired(self) -> int:
        self._ensure_open()
        events: list[RemovalEvent[K, V]] = []
        now = self._clock()
        try:
            with self._maintenance:
                events.extend(self._drain_locked())
                with self._locks.held_all():
                    stale = [
                        (key, entry)
                        for key, entry in self._data.items()
                        if entry.is_expired(now)
                    ]
                    for key, entry in stale:
                        events.append(
                            self._remove_locked(key, entry, RemovalCause.EXPIRED)
                        )
                        self._stats.record_expiration()
        finally:
            self._dispatch(events)
        return sum(event.cause is RemovalCause.EXPIRED for event in events)

    # ------------------------------------------------------------------
    # Listener handling

    def _dispatch(self, events: Sequence[RemovalEvent[K, V]]) -> None:
        if not events:
            return
        with self._listener_lock:
            listeners = tuple(self._listeners)
        for event in events:
            for listener in listeners:
                try:
                    listener.on_removal(event.key, event.value, event.cause)
                except Exception:
                    self._stats.record_listener_failure()

    def add_listener(self, listener: RemovalListener[K, V]) -> None:
        self._ensure_open()
        with self._listener_lock:
            self._listeners.append(listener)

    # ------------------------------------------------------------------
    # Introspection and mapping protocol

    @property
    def stats(self) -> StatsSnapshot:
        return self._stats.snapshot()

    @property
    def max_size(self) -> int:
        return self._max_size

    @property
    def policy_name(self) -> str:
        return self._policy.name

    @property
    def stripe_count(self) -> int:
        return self._locks.stripe_count

    @property
    def physical_size(self) -> int:
        with self._locks.held_all():
            return len(self._data)

    def pending_reads(self) -> int:
        return self._read_buffer.pending()

    def keys(self) -> list[K]:
        self._ensure_open()
        now = self._clock()
        with self._locks.held_all():
            return [
                key
                for key, entry in self._data.items()
                if not entry.is_expired(now)
            ]

    def remaining_ttl(self, key: K) -> float | None:
        self._ensure_open()
        now = self._clock()
        with self._locks.lock_for(key):
            entry = self._data.get(key)
            if entry is None or entry.is_expired(now):
                return None
            return entry.remaining_ttl(now)

    def validate_invariants(self) -> bool:
        self._ensure_open()
        with self._maintenance:
            events = self._drain_locked()
            with self._locks.held_all():
                policy_keys = list(self._policy)
                data_keys = list(self._data)
                if len(policy_keys) != len(set(policy_keys)):
                    raise CacheInvariantError("policy contains duplicate keys")
                if set(policy_keys) != set(data_keys):
                    missing = set(data_keys) - set(policy_keys)
                    orphaned = set(policy_keys) - set(data_keys)
                    raise CacheInvariantError(
                        "policy/data mismatch "
                        f"missing={missing!r} orphaned={orphaned!r}"
                    )
        self._dispatch(events)
        return True

    def __len__(self) -> int:
        return len(self.keys())

    def __contains__(self, key: object) -> bool:
        self._ensure_open()
        now = self._clock()
        with self._locks.lock_for(key):
            entry = self._data.get(key)  # type: ignore[arg-type]
            if entry is None:
                return False
            if not entry.is_expired(now):
                return True
        self._queue_expiry(key)  # type: ignore[arg-type]
        self._maybe_maintain()
        return False

    def __iter__(self) -> Iterator[K]:
        return iter(self.keys())

    def __getitem__(self, key: K) -> V:
        value = self.get(key, MISSING)
        if value is MISSING:
            raise KeyError(key)
        return value

    def __setitem__(self, key: K, value: V) -> None:
        self.put(key, value)

    def __delitem__(self, key: K) -> None:
        if not self.invalidate(key):
            raise KeyError(key)

    def __repr__(self) -> str:
        state = "closed" if self.closed else "open"
        return (
            f"Cache(policy={self.policy_name}, size={self.physical_size}/"
            f"{self._max_size}, stripes={self.stripe_count}, state={state})"
        )
