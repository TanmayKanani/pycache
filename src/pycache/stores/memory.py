"""Thread-safe in-memory backing store."""

from __future__ import annotations

import threading
from collections.abc import Hashable
from typing import Any, Generic, TypeVar

from .._sentinel import MISSING
from ..exceptions import StoreClosedError
from .base import BackingStore

K = TypeVar("K", bound=Hashable)
V = TypeVar("V")


class DictStore(BackingStore[K, V], Generic[K, V]):
    def __init__(self) -> None:
        self._data: dict[K, V] = {}
        self._lock = threading.RLock()
        self._closed = False

    def _ensure_open(self) -> None:
        if self._closed:
            raise StoreClosedError("backing store is closed")

    def load(self, key: K, default: Any = None) -> Any:
        with self._lock:
            self._ensure_open()
            return self._data[key] if key in self._data else default

    def save(self, key: K, value: V) -> None:
        with self._lock:
            self._ensure_open()
            self._data[key] = value

    def delete(self, key: K) -> None:
        with self._lock:
            self._ensure_open()
            self._data.pop(key, None)

    def close(self) -> None:
        with self._lock:
            self._closed = True

    def snapshot(self) -> dict[K, V]:
        with self._lock:
            self._ensure_open()
            return dict(self._data)

    def __len__(self) -> int:
        with self._lock:
            return len(self._data)


__all__ = ["DictStore", "MISSING"]
