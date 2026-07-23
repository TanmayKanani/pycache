from __future__ import annotations

import threading

import pytest


class FakeClock:
    def __init__(self, start: float = 100.0) -> None:
        self._value = start
        self._lock = threading.Lock()

    def __call__(self) -> float:
        with self._lock:
            return self._value

    def advance(self, seconds: float) -> None:
        with self._lock:
            self._value += seconds


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()
