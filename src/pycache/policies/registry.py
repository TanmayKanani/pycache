"""Thread-safe policy registry."""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Any

from .base import EvictionPolicy
from .lfu import LFUPolicy, WindowedLFUPolicy
from .recency import FIFOPolicy, LRUPolicy

PolicyFactory = Callable[..., EvictionPolicy[Any]]

_REGISTRY: dict[str, PolicyFactory] = {
    "fifo": FIFOPolicy,
    "lfu": LFUPolicy,
    "lru": LRUPolicy,
    "wlfu": WindowedLFUPolicy,
}
_LOCK = threading.RLock()


def create_policy(name: str, **options: Any) -> EvictionPolicy[Any]:
    normalized = name.strip().lower()
    with _LOCK:
        factory = _REGISTRY.get(normalized)
    if factory is None:
        raise ValueError(
            f"unknown policy {name!r}; available: {available_policies()}"
        )
    try:
        return factory(**options)
    except TypeError as exc:
        raise ValueError(
            f"invalid options for policy {normalized!r}: {options!r}"
        ) from exc


def register_policy(
    name: str,
    factory: PolicyFactory,
    *,
    replace: bool = False,
) -> None:
    normalized = name.strip().lower()
    if not normalized or not normalized.replace("-", "_").isidentifier():
        raise ValueError("policy name must be a non-empty identifier")
    if not callable(factory):
        raise TypeError("factory must be callable")
    with _LOCK:
        if normalized in _REGISTRY and not replace:
            raise ValueError(f"policy {normalized!r} is already registered")
        probe = factory()
        if not isinstance(probe, EvictionPolicy):
            raise TypeError("factory must create an EvictionPolicy")
        _REGISTRY[normalized] = factory


def unregister_policy(name: str) -> None:
    normalized = name.strip().lower()
    with _LOCK:
        if normalized in {"fifo", "lfu", "lru", "wlfu"}:
            raise ValueError("built-in policies cannot be unregistered")
        _REGISTRY.pop(normalized, None)


def available_policies() -> list[str]:
    with _LOCK:
        return sorted(_REGISTRY)
