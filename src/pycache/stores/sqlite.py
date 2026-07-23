"""Durable SQLite backing store."""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Hashable
from pathlib import Path
from typing import Any, Generic, TypeVar

from ..exceptions import StoreClosedError
from .base import BackingStore
from .serializers import PickleSerializer, Serializer

K = TypeVar("K", bound=Hashable)
V = TypeVar("V")


class SQLiteStore(BackingStore[K, V], Generic[K, V]):
    """SQLite store with per-thread connections and configurable serializers.

    The default pickle serializer supports arbitrary Python objects, but the
    database must be trusted. Use ``JsonSerializer`` for untrusted or portable
    JSON-compatible data.
    """

    def __init__(
        self,
        path: str | Path = ":memory:",
        *,
        table: str = "pycache_entries",
        key_serializer: Serializer | None = None,
        value_serializer: Serializer | None = None,
        timeout: float = 5.0,
    ) -> None:
        if not table.isidentifier():
            raise ValueError("table must be a valid SQL identifier")
        if timeout <= 0:
            raise ValueError("timeout must be positive")
        self._path = str(path)
        self._table = table
        self._key_serializer = key_serializer or PickleSerializer()
        self._value_serializer = value_serializer or PickleSerializer()
        self._timeout = timeout
        self._memory = self._path == ":memory:"
        self._local = threading.local()
        self._connection_lock = threading.RLock()
        self._write_lock = threading.Lock()
        self._connections: set[sqlite3.Connection] = set()
        self._shared_connection: sqlite3.Connection | None = None
        self._closed = False
        self._initialize_schema()

    def _ensure_open(self) -> None:
        if self._closed:
            raise StoreClosedError("SQLiteStore is closed")

    def _new_connection(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            self._path,
            timeout=self._timeout,
            check_same_thread=False,
        )
        connection.execute(f"PRAGMA busy_timeout = {int(self._timeout * 1000)}")
        if not self._memory:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.execute("PRAGMA synchronous = NORMAL")
        return connection

    def _connect(self) -> sqlite3.Connection:
        with self._connection_lock:
            self._ensure_open()
            if self._memory:
                if self._shared_connection is None:
                    self._shared_connection = self._new_connection()
                    self._connections.add(self._shared_connection)
                return self._shared_connection

            connection = getattr(self._local, "connection", None)
            if connection is None:
                connection = self._new_connection()
                self._local.connection = connection
                self._connections.add(connection)
            return connection

    def _initialize_schema(self) -> None:
        connection = self._connect()
        with self._write_lock:
            connection.execute(
                f"CREATE TABLE IF NOT EXISTS {self._table} ("
                "key BLOB PRIMARY KEY, value BLOB NOT NULL)"
            )
            connection.commit()

    def load(self, key: K, default: Any = None) -> Any:
        connection = self._connect()
        encoded_key = self._key_serializer.dumps(key)
        if self._memory:
            with self._write_lock:
                row = connection.execute(
                    f"SELECT value FROM {self._table} WHERE key = ?",
                    (encoded_key,),
                ).fetchone()
        else:
            row = connection.execute(
                f"SELECT value FROM {self._table} WHERE key = ?",
                (encoded_key,),
            ).fetchone()
        return default if row is None else self._value_serializer.loads(row[0])

    def save(self, key: K, value: V) -> None:
        connection = self._connect()
        payload = (
            self._key_serializer.dumps(key),
            self._value_serializer.dumps(value),
        )
        with self._write_lock:
            connection.execute(
                f"INSERT INTO {self._table} (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                payload,
            )
            connection.commit()

    def delete(self, key: K) -> None:
        connection = self._connect()
        with self._write_lock:
            connection.execute(
                f"DELETE FROM {self._table} WHERE key = ?",
                (self._key_serializer.dumps(key),),
            )
            connection.commit()

    def close(self) -> None:
        with self._connection_lock:
            if self._closed:
                return
            self._closed = True
            connections = list(self._connections)
            self._connections.clear()
            self._shared_connection = None
        for connection in connections:
            connection.close()


__all__ = ["SQLiteStore"]
