"""Backing-store contract."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Hashable
from typing import Any, Generic, TypeVar, overload

from .._sentinel import MISSING

K = TypeVar("K", bound=Hashable)
V = TypeVar("V")
T = TypeVar("T")


class BackingStore(ABC, Generic[K, V]):
    """A slower tier behind the in-memory cache."""

    @overload
    def load(self, key: K) -> V | None: ...

    @overload
    def load(self, key: K, default: T) -> V | T: ...

    @abstractmethod
    def load(self, key: K, default: Any = None) -> Any: ...

    @abstractmethod
    def save(self, key: K, value: V) -> None: ...

    @abstractmethod
    def delete(self, key: K) -> None: ...

    def close(self) -> None:
        return None

    def __enter__(self) -> "BackingStore[K, V]":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


class NullStore(BackingStore[Any, Any]):
    def load(self, key: Any, default: Any = None) -> Any:
        return default

    def save(self, key: Any, value: Any) -> None:
        return None

    def delete(self, key: Any) -> None:
        return None


__all__ = ["BackingStore", "MISSING", "NullStore"]
