from __future__ import annotations

import asyncio

import pytest

from pycache import cached


def test_cached_memoizes_and_exposes_controls() -> None:
    calls: list[int] = []

    @cached(max_size=4, policy="lfu")
    def square(number: int) -> int:
        calls.append(number)
        return number * number

    assert square(4) == 16
    assert square(4) == 16
    assert calls == [4]
    assert square.cache_stats().hits == 1
    assert square.invalidate(4)
    assert not square.invalidate(4)
    assert square.cache_parameters()["policy"] == "lfu"
    square.cache_clear()
    square.cache_close()


def test_default_key_includes_kwargs() -> None:
    @cached(max_size=4)
    def add(a: int, b: int = 1) -> int:
        return a + b

    assert add(1, b=2) == 3
    assert add(1, b=5) == 6


def test_custom_key_function() -> None:
    @cached(max_size=4, key_fn=lambda user: user["id"])
    def name(user: dict[str, object]) -> object:
        return user["name"]

    assert name({"id": 1, "name": "first"}) == "first"
    assert name({"id": 1, "name": "second"}) == "first"


def test_typed_distinguishes_equal_values_with_different_types() -> None:
    calls: list[object] = []

    @cached(max_size=4, typed=True)
    def identity(value: object) -> object:
        calls.append(value)
        return value

    identity(1)
    identity(True)
    assert len(calls) == 2


def test_unhashable_arguments_fail_clearly() -> None:
    @cached(max_size=4)
    def count(values: list[int]) -> int:
        return len(values)

    with pytest.raises(TypeError):
        count([1, 2])


def test_async_functions_are_rejected() -> None:
    with pytest.raises(TypeError, match="synchronous"):
        @cached()
        async def asynchronous() -> int:
            await asyncio.sleep(0)
            return 1
