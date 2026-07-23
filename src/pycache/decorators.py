"""Function memoization decorator built on PyCache."""

from __future__ import annotations

import functools
import inspect
from collections.abc import Callable, Hashable
from typing import Any, ParamSpec, TypeVar, cast

from .core.cache import Cache
from .policies import create_policy

P = ParamSpec("P")
R = TypeVar("R")


def _default_key(
    args: tuple[Any, ...],
    kwargs: dict[str, Any],
    *,
    typed: bool,
) -> Hashable:
    key: tuple[Any, ...] = (args, tuple(sorted(kwargs.items())))
    if typed:
        key += (
            tuple(type(value) for value in args),
            tuple((name, type(value)) for name, value in sorted(kwargs.items())),
        )
    hash(key)  # fail early with the same requirement as functools.lru_cache
    return key


def cached(
    max_size: int = 128,
    *,
    policy: str = "lru",
    ttl: float | None = None,
    key_fn: Callable[P, Hashable] | None = None,
    typed: bool = False,
) -> Callable[[Callable[P, R]], Callable[P, R]]:
    """Memoize a synchronous function with TTL, policies and live statistics."""

    def decorate(function: Callable[P, R]) -> Callable[P, R]:
        if inspect.iscoroutinefunction(function):
            raise TypeError("@cached supports synchronous functions only")

        cache: Cache[Hashable, R] = Cache(
            max_size=max_size,
            policy=create_policy(policy),
            ttl=ttl,
        )

        @functools.wraps(function)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            key = (
                key_fn(*args, **kwargs)
                if key_fn is not None
                else _default_key(args, kwargs, typed=typed)
            )
            return cache.get_or_load(key, lambda _: function(*args, **kwargs))

        def invalidate(*args: P.args, **kwargs: P.kwargs) -> bool:
            key = (
                key_fn(*args, **kwargs)
                if key_fn is not None
                else _default_key(args, kwargs, typed=typed)
            )
            return cache.invalidate(key)

        wrapper.cache = cache  # type: ignore[attr-defined]
        wrapper.cache_stats = lambda: cache.stats  # type: ignore[attr-defined]
        wrapper.cache_clear = cache.clear  # type: ignore[attr-defined]
        wrapper.cache_close = cache.close  # type: ignore[attr-defined]
        wrapper.invalidate = invalidate  # type: ignore[attr-defined]
        wrapper.cache_parameters = lambda: {  # type: ignore[attr-defined]
            "max_size": max_size,
            "policy": policy,
            "ttl": ttl,
            "typed": typed,
        }
        return cast(Callable[P, R], wrapper)

    return decorate


__all__ = ["cached"]
