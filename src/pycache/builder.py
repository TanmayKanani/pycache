"""Fluent, single-use cache builder."""

from __future__ import annotations

import time
from collections.abc import Callable, Hashable
from typing import Any, Generic, TypeVar

from .core.cache import Cache
from .listeners import CallbackRemovalListener, RemovalCause, RemovalListener
from .policies import EvictionPolicy, create_policy
from .stores import BackingStore

K = TypeVar("K", bound=Hashable)
V = TypeVar("V")


class CacheBuilder(Generic[K, V]):
    """Build a cache without a large optional-argument constructor call.

    Builders are deliberately single-use. Reusing one could accidentally make
    two caches share a mutable policy or backing-store instance.
    """

    def __init__(self) -> None:
        self._max_size = 1024
        self._policy_name = "lru"
        self._policy_options: dict[str, Any] = {}
        self._policy_instance: EvictionPolicy[K] | None = None
        self._ttl: float | None = None
        self._store: BackingStore[K, V] | None = None
        self._write_through = False
        self._listeners: list[RemovalListener[K, V]] = []
        self._stripes = 16
        self._read_buffer_capacity = 64
        self._clock: Callable[[], float] = time.monotonic
        self._built = False

    def max_size(self, size: int) -> "CacheBuilder[K, V]":
        self._max_size = size
        return self

    def policy(
        self,
        policy: str | EvictionPolicy[K],
        **options: Any,
    ) -> "CacheBuilder[K, V]":
        if isinstance(policy, str):
            self._policy_name = policy
            self._policy_options = dict(options)
            self._policy_instance = None
        else:
            if options:
                raise ValueError("policy options require a string policy name")
            self._policy_instance = policy
        return self

    def ttl(self, seconds: float | None) -> "CacheBuilder[K, V]":
        self._ttl = seconds
        return self

    def store(
        self,
        store: BackingStore[K, V],
        *,
        write_through: bool = True,
    ) -> "CacheBuilder[K, V]":
        self._store = store
        self._write_through = write_through
        return self

    def concurrency(
        self,
        *,
        stripes: int = 16,
        read_buffer_capacity: int = 64,
    ) -> "CacheBuilder[K, V]":
        self._stripes = stripes
        self._read_buffer_capacity = read_buffer_capacity
        return self

    def clock(self, clock: Callable[[], float]) -> "CacheBuilder[K, V]":
        """Inject a monotonic clock, mainly for deterministic tests."""
        self._clock = clock
        return self

    def on_removal(
        self,
        listener: RemovalListener[K, V] | Callable[[K, V, RemovalCause], None],
    ) -> "CacheBuilder[K, V]":
        if isinstance(listener, RemovalListener):
            self._listeners.append(listener)
        else:
            self._listeners.append(CallbackRemovalListener(listener))
        return self

    def build(self) -> Cache[K, V]:
        if self._built:
            raise RuntimeError("CacheBuilder is single-use; create a new builder")
        self._built = True
        policy = (
            self._policy_instance
            if self._policy_instance is not None
            else create_policy(self._policy_name, **self._policy_options)
        )
        return Cache(
            max_size=self._max_size,
            policy=policy,
            ttl=self._ttl,
            store=self._store,
            write_through=self._write_through,
            listeners=self._listeners,
            stripes=self._stripes,
            read_buffer_capacity=self._read_buffer_capacity,
            clock=self._clock,
        )


__all__ = ["CacheBuilder"]
