"""Thread-safe cache statistics."""

from __future__ import annotations

import threading
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class StatsSnapshot:
    hits: int = 0
    misses: int = 0
    evictions: int = 0
    expirations: int = 0
    loads: int = 0
    load_failures: int = 0
    store_hits: int = 0
    store_misses: int = 0
    store_write_failures: int = 0
    listener_failures: int = 0
    dropped_read_events: int = 0
    total_load_time: float = 0.0

    @property
    def requests(self) -> int:
        return self.hits + self.misses

    @property
    def hit_rate(self) -> float:
        return self.hits / self.requests if self.requests else 0.0

    @property
    def miss_rate(self) -> float:
        return self.misses / self.requests if self.requests else 0.0

    @property
    def average_load_time(self) -> float:
        return self.total_load_time / self.loads if self.loads else 0.0

    def __str__(self) -> str:
        return (
            f"hits={self.hits} misses={self.misses} "
            f"hit_rate={self.hit_rate:.1%} evictions={self.evictions} "
            f"expirations={self.expirations} loads={self.loads}"
        )


class CacheStats:
    __slots__ = ("_lock", "_values")

    _COUNTERS = (
        "hits",
        "misses",
        "evictions",
        "expirations",
        "loads",
        "load_failures",
        "store_hits",
        "store_misses",
        "store_write_failures",
        "listener_failures",
        "dropped_read_events",
    )

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._values: dict[str, int | float] = {
            **{name: 0 for name in self._COUNTERS},
            "total_load_time": 0.0,
        }

    def _increment(self, name: str, amount: int = 1) -> None:
        with self._lock:
            self._values[name] = int(self._values[name]) + amount

    def record_hit(self) -> None:
        self._increment("hits")

    def record_miss(self) -> None:
        self._increment("misses")

    def record_eviction(self) -> None:
        self._increment("evictions")

    def record_expiration(self) -> None:
        self._increment("expirations")

    def record_store_hit(self) -> None:
        self._increment("store_hits")

    def record_store_miss(self) -> None:
        self._increment("store_misses")

    def record_store_write_failure(self) -> None:
        self._increment("store_write_failures")

    def record_listener_failure(self) -> None:
        self._increment("listener_failures")

    def record_dropped_read_event(self) -> None:
        self._increment("dropped_read_events")

    def record_load(self, elapsed: float, *, failed: bool = False) -> None:
        with self._lock:
            self._values["loads"] = int(self._values["loads"]) + 1
            self._values["total_load_time"] = (
                float(self._values["total_load_time"]) + elapsed
            )
            if failed:
                self._values["load_failures"] = (
                    int(self._values["load_failures"]) + 1
                )

    def snapshot(self) -> StatsSnapshot:
        with self._lock:
            return StatsSnapshot(**self._values)  # type: ignore[arg-type]

    def add_snapshot(self, snapshot: StatsSnapshot) -> None:
        with self._lock:
            for name in self._COUNTERS:
                self._values[name] = int(self._values[name]) + int(
                    getattr(snapshot, name)
                )
            self._values["total_load_time"] = (
                float(self._values["total_load_time"])
                + snapshot.total_load_time
            )

    def reset(self) -> None:
        with self._lock:
            for name in self._COUNTERS:
                self._values[name] = 0
            self._values["total_load_time"] = 0.0
