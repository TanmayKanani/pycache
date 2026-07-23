"""Serialization strategies for SQLiteStore."""

from __future__ import annotations

import json
import pickle
from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class Serializer(Protocol):
    def dumps(self, value: Any) -> bytes: ...

    def loads(self, payload: bytes) -> Any: ...


class PickleSerializer:
    """Arbitrary Python values; only use with trusted database contents."""

    def dumps(self, value: Any) -> bytes:
        return pickle.dumps(value, protocol=pickle.HIGHEST_PROTOCOL)

    def loads(self, payload: bytes) -> Any:
        return pickle.loads(payload)  # noqa: S301 - documented trusted-data boundary


class JsonSerializer:
    """Safer serializer for JSON-compatible values."""

    def dumps(self, value: Any) -> bytes:
        return json.dumps(value, separators=(",", ":"), sort_keys=True).encode("utf-8")

    def loads(self, payload: bytes) -> Any:
        return json.loads(payload.decode("utf-8"))


__all__ = ["JsonSerializer", "PickleSerializer", "Serializer"]
