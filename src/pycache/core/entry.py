"""Cache entry value object."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Generic, TypeVar

V = TypeVar("V")


@dataclass(slots=True)
class CacheEntry(Generic[V]):
    value: V
    created_at: float
    expires_at: float | None
    generation: int

    @classmethod
    def create(
        cls,
        value: V,
        *,
        now: float,
        ttl: float | None,
        generation: int,
    ) -> "CacheEntry[V]":
        return cls(
            value=value,
            created_at=now,
            expires_at=None if ttl is None else now + ttl,
            generation=generation,
        )

    def is_expired(self, now: float) -> bool:
        return self.expires_at is not None and now >= self.expires_at

    def remaining_ttl(self, now: float) -> float | None:
        if self.expires_at is None:
            return None
        return max(0.0, self.expires_at - now)
