"""FIFO and LRU policies backed by OrderedDict."""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Hashable, Iterator
from typing import TypeVar

from .base import EvictionPolicy

K = TypeVar("K", bound=Hashable)


class FIFOPolicy(EvictionPolicy[K]):
    __slots__ = ("_order",)

    def __init__(self) -> None:
        self._order: OrderedDict[K, None] = OrderedDict()

    def record_access(self, key: K) -> None:
        return None

    def record_insert(self, key: K) -> None:
        self._order[key] = None
        self._order.move_to_end(key)

    def record_removal(self, key: K) -> None:
        self._order.pop(key, None)

    def evict_candidate(self) -> K | None:
        return next(iter(self._order), None)

    def clear(self) -> None:
        self._order.clear()

    def __len__(self) -> int:
        return len(self._order)

    def __iter__(self) -> Iterator[K]:
        return iter(self._order)


class LRUPolicy(FIFOPolicy[K]):
    __slots__ = ()

    def record_access(self, key: K) -> None:
        if key in self._order:
            self._order.move_to_end(key)
