"""Approximate high-concurrency cache composed of independent shards."""

from __future__ import annotations

from collections.abc import Callable, Hashable
from typing import Any, Generic, TypeVar

from .._sentinel import MISSING
from ..core.cache import Cache
from ..core.stats import CacheStats, StatsSnapshot
from ..policies import EvictionPolicy, create_policy

K = TypeVar("K", bound=Hashable)
V = TypeVar("V")


class ShardedCache(Generic[K, V]):
    """Routes each key to one independent cache shard.

    Per-shard eviction is approximate globally, but removes the global policy
    lock and is useful when exact cross-shard LRU order is less important than
    contention reduction.
    """

    def __init__(
        self,
        max_size: int = 1024,
        *,
        shards: int = 16,
        policy: str = "lru",
        policy_factory: Callable[[], EvictionPolicy[K]] | None = None,
        ttl: float | None = None,
        stripes_per_shard: int = 4,
    ) -> None:
        if shards <= 0:
            raise ValueError("shards must be positive")
        if max_size < shards:
            raise ValueError("max_size must be at least the number of shards")
        if stripes_per_shard <= 0:
            raise ValueError("stripes_per_shard must be positive")

        self._shard_count = shards
        self._mask = shards - 1 if shards & (shards - 1) == 0 else None
        self._policy_name = policy
        self._closed = False

        quotient, remainder = divmod(max_size, shards)
        capacities = [quotient + (1 if i < remainder else 0) for i in range(shards)]
        factory = policy_factory or (lambda: create_policy(policy))
        self._shards = [
            Cache[K, V](
                max_size=capacity,
                policy=factory(),
                ttl=ttl,
                stripes=stripes_per_shard,
            )
            for capacity in capacities
        ]

    def _shard_for(self, key: Hashable) -> Cache[K, V]:
        value = hash(key)
        index = (
            value & self._mask
            if self._mask is not None
            else value % self._shard_count
        )
        return self._shards[index]

    def get(self, key: K, default: Any = None) -> Any:
        return self._shard_for(key).get(key, default)

    def peek(self, key: K, default: Any = None) -> Any:
        return self._shard_for(key).peek(key, default)

    def put(self, key: K, value: V, *, ttl: float | None | Any = MISSING) -> None:
        self._shard_for(key).put(key, value, ttl=ttl)

    def get_or_load(
        self,
        key: K,
        loader: Callable[[K], V],
        *,
        ttl: float | None | Any = MISSING,
    ) -> V:
        return self._shard_for(key).get_or_load(key, loader, ttl=ttl)

    def invalidate(self, key: K) -> bool:
        return self._shard_for(key).invalidate(key)

    def clear(self) -> int:
        return sum(shard.clear() for shard in self._shards)

    def purge_expired(self) -> int:
        return sum(shard.purge_expired() for shard in self._shards)

    def maintenance(self) -> int:
        return sum(shard.maintenance() for shard in self._shards)

    def validate_invariants(self) -> bool:
        return all(shard.validate_invariants() for shard in self._shards)

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        for shard in self._shards:
            shard.close()

    @property
    def stats(self) -> StatsSnapshot:
        merged = CacheStats()
        for shard in self._shards:
            merged.add_snapshot(shard.stats)
        return merged.snapshot()

    @property
    def shard_count(self) -> int:
        return self._shard_count

    @property
    def max_size(self) -> int:
        return sum(shard.max_size for shard in self._shards)

    def shard_sizes(self) -> list[int]:
        return [shard.physical_size for shard in self._shards]

    def __len__(self) -> int:
        return sum(len(shard) for shard in self._shards)

    def __contains__(self, key: object) -> bool:
        return key in self._shard_for(key)

    def __getitem__(self, key: K) -> V:
        return self._shard_for(key)[key]

    def __setitem__(self, key: K, value: V) -> None:
        self.put(key, value)

    def __enter__(self) -> "ShardedCache[K, V]":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def __repr__(self) -> str:
        return (
            f"ShardedCache(policy={self._policy_name}, shards={self._shard_count}, "
            f"size={len(self)}/{self.max_size})"
        )


__all__ = ["ShardedCache"]
