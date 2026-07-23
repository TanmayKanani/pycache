"""PyCache exception hierarchy."""

from __future__ import annotations


class PyCacheError(Exception):
    """Base class for all library-specific errors."""


class CacheClosedError(PyCacheError, RuntimeError):
    """Raised when an operation targets a closed cache."""


class CacheInvariantError(PyCacheError, RuntimeError):
    """Raised when policy state and entry state diverge."""


class StoreError(PyCacheError):
    """Base class for backing-store failures."""


class StoreClosedError(StoreError, RuntimeError):
    """Raised when a closed backing store is used."""


class StoreReadError(StoreError):
    """Raised when a backing-store read fails."""


class StoreWriteError(StoreError):
    """Raised when a synchronous backing-store mutation fails."""


__all__ = [
    "CacheClosedError",
    "PyCacheError",
    "CacheInvariantError",
    "StoreClosedError",
    "StoreError",
    "StoreReadError",
    "StoreWriteError",
]
