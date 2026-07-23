"""Eviction policy contract."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Hashable, Iterator
from typing import Generic, TypeVar

K = TypeVar("K", bound=Hashable)


class EvictionPolicy(ABC, Generic[K]):
    """Tracks keys only and names the next eviction victim."""

    @abstractmethod
    def record_access(self, key: K) -> None: ...

    @abstractmethod
    def record_insert(self, key: K) -> None: ...

    @abstractmethod
    def record_removal(self, key: K) -> None: ...

    @abstractmethod
    def evict_candidate(self) -> K | None:
        """Return, but do not remove, the next victim."""

    @abstractmethod
    def clear(self) -> None: ...

    @abstractmethod
    def __len__(self) -> int: ...

    @abstractmethod
    def __iter__(self) -> Iterator[K]:
        """Iterate in eviction order."""

    @property
    def name(self) -> str:
        return type(self).__name__.removesuffix("Policy").upper()

    def __repr__(self) -> str:
        return f"{type(self).__name__}(size={len(self)})"
