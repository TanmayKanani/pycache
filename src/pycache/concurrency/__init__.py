from __future__ import annotations

from typing import TYPE_CHECKING, Any

from .striped import ReadBuffer, StripedLock

if TYPE_CHECKING:
    from .sharded import ShardedCache

__all__ = ["ReadBuffer", "ShardedCache", "StripedLock"]


def __getattr__(name: str) -> Any:
    if name == "ShardedCache":
        from .sharded import ShardedCache

        return ShardedCache
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
