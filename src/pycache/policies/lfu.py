"""O(1) LFU with LRU tie-breaking and optional frequency aging."""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Hashable, Iterator
from typing import TypeVar

from .base import EvictionPolicy

K = TypeVar("K", bound=Hashable)


class _FrequencyNode:
    __slots__ = ("frequency", "keys", "next", "previous")

    def __init__(self, frequency: int) -> None:
        self.frequency = frequency
        self.keys: OrderedDict[Hashable, None] = OrderedDict()
        self.previous: _FrequencyNode | None = None
        self.next: _FrequencyNode | None = None

    def insert_after(self, node: "_FrequencyNode") -> None:
        self.previous = node
        self.next = node.next
        assert node.next is not None
        node.next.previous = self
        node.next = self

    def unlink(self) -> None:
        assert self.previous is not None and self.next is not None
        self.previous.next = self.next
        self.next.previous = self.previous
        self.previous = None
        self.next = None


class LFUPolicy(EvictionPolicy[K]):
    """Least frequently used, with LRU order inside equal frequencies."""

    __slots__ = ("_head", "_node_by_key", "_tail")

    def __init__(self) -> None:
        self._head = _FrequencyNode(0)
        self._tail = _FrequencyNode(-1)
        self._head.next = self._tail
        self._tail.previous = self._head
        self._node_by_key: dict[K, _FrequencyNode] = {}

    def record_insert(self, key: K) -> None:
        if key in self._node_by_key:
            self.record_access(key)
            return
        first = self._head.next
        assert first is not None
        if first is self._tail or first.frequency != 1:
            first = _FrequencyNode(1)
            first.insert_after(self._head)
        first.keys[key] = None
        self._node_by_key[key] = first

    def record_access(self, key: K) -> None:
        node = self._node_by_key.get(key)
        if node is None:
            return
        target = node.next
        assert target is not None
        if target is self._tail or target.frequency != node.frequency + 1:
            target = _FrequencyNode(node.frequency + 1)
            target.insert_after(node)

        del node.keys[key]
        target.keys[key] = None
        self._node_by_key[key] = target
        if not node.keys:
            node.unlink()

    def record_removal(self, key: K) -> None:
        node = self._node_by_key.pop(key, None)
        if node is None:
            return
        del node.keys[key]
        if not node.keys:
            node.unlink()

    def evict_candidate(self) -> K | None:
        first = self._head.next
        if first is self._tail:
            return None
        assert first is not None
        return next(iter(first.keys), None)  # type: ignore[return-value]

    def frequency_of(self, key: K) -> int:
        node = self._node_by_key.get(key)
        return 0 if node is None else node.frequency

    def clear(self) -> None:
        self._head.next = self._tail
        self._tail.previous = self._head
        self._node_by_key.clear()

    def __len__(self) -> int:
        return len(self._node_by_key)

    def __iter__(self) -> Iterator[K]:
        node = self._head.next
        while node is not None and node is not self._tail:
            yield from node.keys  # type: ignore[misc]
            node = node.next


class WindowedLFUPolicy(LFUPolicy[K]):
    """LFU that periodically halves frequencies to forget stale popularity."""

    __slots__ = ("_accesses", "_window")

    def __init__(self, window: int = 10_000) -> None:
        if window <= 0:
            raise ValueError("window must be positive")
        super().__init__()
        self._window = window
        self._accesses = 0

    def record_access(self, key: K) -> None:
        if key not in self._node_by_key:
            return
        super().record_access(key)
        self._accesses += 1
        if self._accesses >= max(self._window, len(self._node_by_key)):
            self._decay()

    def clear(self) -> None:
        super().clear()
        self._accesses = 0

    def _decay(self) -> None:
        # Capture current eviction order so the LRU tie-break inside a
        # frequency bucket survives the rebuild.
        ordered = list(self)
        frequencies = {
            key: max(1, self._node_by_key[key].frequency // 2) for key in ordered
        }
        super().clear()
        self._accesses = 0

        current_frequency: int | None = None
        node: _FrequencyNode | None = None
        for key in ordered:
            frequency = frequencies[key]
            if frequency != current_frequency:
                node = _FrequencyNode(frequency)
                previous = self._tail.previous
                assert previous is not None
                node.insert_after(previous)
                current_frequency = frequency
            assert node is not None
            node.keys[key] = None
            self._node_by_key[key] = node
