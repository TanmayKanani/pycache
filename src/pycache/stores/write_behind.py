"""Bounded write-behind persistence with coalescing and stable flushing."""

from __future__ import annotations

import threading
import time
from collections import OrderedDict
from collections.abc import Hashable
from dataclasses import dataclass
from typing import Any, Generic, TypeVar

from ..exceptions import StoreClosedError
from .base import BackingStore

K = TypeVar("K", bound=Hashable)
V = TypeVar("V")


@dataclass(frozen=True, slots=True)
class _Operation(Generic[V]):
    delete: bool
    value: V | None = None


class WriteBehindStore(BackingStore[K, V], Generic[K, V]):
    """Makes writes asynchronous while preserving per-key ordering.

    A bounded ordered map is used instead of a plain queue. Later operations
    for a key replace earlier ones, so repeated writes are coalesced. A flush
    completes only when both the pending queue and the in-flight batch are
    empty; this avoids the common false-success race.
    """

    def __init__(
        self,
        delegate: BackingStore[K, V],
        *,
        flush_interval: float = 0.1,
        max_batch: int = 256,
        max_pending: int = 10_000,
        retry_backoff: float = 0.05,
    ) -> None:
        if flush_interval <= 0:
            raise ValueError("flush_interval must be positive")
        if max_batch <= 0:
            raise ValueError("max_batch must be positive")
        if max_pending <= 0:
            raise ValueError("max_pending must be positive")
        if retry_backoff < 0:
            raise ValueError("retry_backoff cannot be negative")

        self._delegate = delegate
        self._flush_interval = flush_interval
        self._max_batch = max_batch
        self._max_pending = max_pending
        self._retry_backoff = retry_backoff

        self._condition = threading.Condition(threading.RLock())
        self._pending: OrderedDict[K, _Operation[V]] = OrderedDict()
        self._inflight = 0
        self._accepting = True
        self._closed = False
        self._stop_requested = False
        self._flush_errors = 0
        self._last_error: BaseException | None = None

        self._worker = threading.Thread(
            target=self._flush_loop,
            name="pycache-write-behind",
            daemon=True,
        )
        self._worker.start()

    def _ensure_accepting(self) -> None:
        if not self._accepting:
            raise StoreClosedError("WriteBehindStore is not accepting writes")

    def _ensure_readable(self) -> None:
        if self._closed:
            raise StoreClosedError("WriteBehindStore is closed")

    def _enqueue(self, key: K, operation: _Operation[V]) -> None:
        with self._condition:
            self._ensure_accepting()
            while len(self._pending) >= self._max_pending and key not in self._pending:
                self._condition.notify_all()
                self._condition.wait(timeout=self._flush_interval)
                self._ensure_accepting()
            self._pending[key] = operation
            self._pending.move_to_end(key)
            self._condition.notify_all()

    def save(self, key: K, value: V) -> None:
        self._enqueue(key, _Operation(delete=False, value=value))

    def delete(self, key: K) -> None:
        self._enqueue(key, _Operation(delete=True))

    def load(self, key: K, default: Any = None) -> Any:
        with self._condition:
            self._ensure_readable()
            operation = self._pending.get(key)
            if operation is not None:
                return default if operation.delete else operation.value
        return self._delegate.load(key, default)

    def _take_batch(self) -> list[tuple[K, _Operation[V]]]:
        batch: list[tuple[K, _Operation[V]]] = []
        while self._pending and len(batch) < self._max_batch:
            batch.append(self._pending.popitem(last=False))
        self._inflight += len(batch)
        self._condition.notify_all()
        return batch

    def _flush_loop(self) -> None:
        while True:
            with self._condition:
                self._condition.wait_for(
                    lambda: bool(self._pending) or self._stop_requested,
                    timeout=self._flush_interval,
                )
                if self._stop_requested and not self._pending and self._inflight == 0:
                    return
                if not self._pending:
                    continue
                batch = self._take_batch()

            failures: list[tuple[K, _Operation[V]]] = []
            for key, operation in batch:
                try:
                    if operation.delete:
                        self._delegate.delete(key)
                    else:
                        self._delegate.save(
                            key, operation.value  # type: ignore[arg-type]
                        )
                except BaseException as exc:  # keep flusher alive on delegate errors
                    failures.append((key, operation))
                    with self._condition:
                        self._flush_errors += 1
                        self._last_error = exc
                finally:
                    with self._condition:
                        self._inflight -= 1
                        self._condition.notify_all()

            if failures:
                with self._condition:
                    # Reinsert oldest failure first, but never overwrite a newer
                    # operation that arrived while the batch was in flight.
                    for key, operation in reversed(failures):
                        if key not in self._pending:
                            self._pending[key] = operation
                            self._pending.move_to_end(key, last=False)
                    self._condition.notify_all()
                if self._retry_backoff:
                    time.sleep(self._retry_backoff)

    def flush(self, timeout: float = 10.0) -> bool:
        """Wait until no pending or in-flight operations remain."""
        if timeout < 0:
            raise ValueError("timeout cannot be negative")
        deadline = time.monotonic() + timeout
        with self._condition:
            self._condition.notify_all()
            while self._pending or self._inflight:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return False
                self._condition.wait(timeout=remaining)
            return True

    def close(self, timeout: float = 10.0) -> None:
        """Reject new writes, flush all accepted writes, then stop the worker."""
        with self._condition:
            if self._closed:
                return
            self._accepting = False
            self._condition.notify_all()

        if not self.flush(timeout=timeout):
            raise TimeoutError(
                "write-behind close timed out with "
                f"pending={self.pending_count()} inflight={self.inflight_count}"
            )

        with self._condition:
            self._stop_requested = True
            self._condition.notify_all()
        self._worker.join(timeout=timeout)
        if self._worker.is_alive():
            raise TimeoutError("write-behind worker did not stop")
        self._delegate.close()
        with self._condition:
            self._closed = True
            self._condition.notify_all()

    def pending_count(self) -> int:
        with self._condition:
            return len(self._pending)

    @property
    def inflight_count(self) -> int:
        with self._condition:
            return self._inflight

    @property
    def flush_errors(self) -> int:
        with self._condition:
            return self._flush_errors

    @property
    def last_error(self) -> BaseException | None:
        with self._condition:
            return self._last_error

    @property
    def worker_alive(self) -> bool:
        return self._worker.is_alive()

    def __repr__(self) -> str:
        return (
            f"WriteBehindStore(pending={self.pending_count()}, "
            f"inflight={self.inflight_count}, delegate={self._delegate!r})"
        )


__all__ = ["WriteBehindStore"]
