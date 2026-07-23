"""Reproducible PyCache benchmark suite.

Run:
    PYTHONPATH=src python benchmarks/benchmark.py --quick
    PYTHONPATH=src python benchmarks/benchmark.py --json benchmarks/results/latest.json

Results are environment-specific evidence, not universal guarantees.
"""

from __future__ import annotations

import argparse
import bisect
import functools
import json
import platform
import random
import statistics
import threading
import time
import tracemalloc
from collections.abc import Callable
from pathlib import Path
from typing import Any

from pycache import Cache, ShardedCache, create_policy


def zipfian_keys(
    key_count: int,
    operation_count: int,
    *,
    alpha: float,
    seed: int = 42,
) -> list[int]:
    rng = random.Random(seed)
    weights = [1.0 / ((index + 1) ** alpha) for index in range(key_count)]
    total = sum(weights)
    cumulative: list[float] = []
    running = 0.0
    for weight in weights:
        running += weight / total
        cumulative.append(running)
    return [
        bisect.bisect_left(cumulative, rng.random())
        for _ in range(operation_count)
    ]


def best_time(function: Callable[[], None], repeats: int = 3) -> float:
    samples: list[float] = []
    for _ in range(repeats):
        started = time.perf_counter()
        function()
        samples.append(time.perf_counter() - started)
    return min(samples)


def percentile(values: list[float], quantile: float) -> float:
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, int(len(ordered) * quantile) - 1))
    return ordered[index]


def throughput_benchmark(operations: int, capacity: int) -> dict[str, Any]:
    keys = zipfian_keys(capacity * 4, operations, alpha=1.0)
    results: dict[str, float] = {}

    @functools.lru_cache(maxsize=capacity)
    def stdlib_loader(key: int) -> int:
        return key * 2

    results["functools_lru"] = operations / best_time(
        lambda: [stdlib_loader(key) for key in keys]
    )

    for policy_name in ("lru", "lfu", "wlfu", "fifo"):
        cache: Cache[int, int] = Cache(
            max_size=capacity,
            policy=create_policy(policy_name),
        )

        def run(target: Cache[int, int] = cache) -> None:
            for key in keys:
                value = target.get(key)
                if value is None:
                    target.put(key, key * 2)

        results[f"pycache_{policy_name}"] = operations / best_time(run)

    return {
        "operations": operations,
        "capacity": capacity,
        "operations_per_second": {
            key: round(value, 2) for key, value in results.items()
        },
    }


def hit_rate_benchmark(operations: int, capacity: int) -> dict[str, Any]:
    rows: dict[str, dict[str, float]] = {}
    for alpha in (0.7, 1.0, 1.3):
        keys = zipfian_keys(capacity * 20, operations, alpha=alpha)
        rates: dict[str, float] = {}
        for policy_name in ("lru", "lfu", "wlfu", "fifo"):
            cache: Cache[int, int] = Cache(
                max_size=capacity,
                policy=create_policy(policy_name),
            )
            for key in keys:
                if cache.get(key) is None:
                    cache.put(key, key)
            rates[policy_name] = round(cache.stats.hit_rate, 6)
        rows[str(alpha)] = rates
    return {"operations": operations, "capacity": capacity, "rates": rows}


def latency_benchmark(operations: int, capacity: int) -> dict[str, Any]:
    cache: Cache[int, int] = Cache(max_size=capacity)
    for key in range(capacity):
        cache.put(key, key)
    samples_microseconds: list[float] = []
    for index in range(operations):
        started = time.perf_counter_ns()
        cache.get(index % capacity)
        samples_microseconds.append((time.perf_counter_ns() - started) / 1_000)
    return {
        "operations": operations,
        "mean_us": round(statistics.fmean(samples_microseconds), 3),
        "p50_us": round(percentile(samples_microseconds, 0.50), 3),
        "p95_us": round(percentile(samples_microseconds, 0.95), 3),
        "p99_us": round(percentile(samples_microseconds, 0.99), 3),
    }


def memory_benchmark(entries: int) -> dict[str, Any]:
    tracemalloc.start()
    before, _ = tracemalloc.get_traced_memory()
    cache: Cache[int, bytes] = Cache(max_size=entries)
    payload = b"x" * 64
    for key in range(entries):
        cache.put(key, payload)
    current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    attributable = max(0, current - before)
    return {
        "entries": entries,
        "payload_bytes": len(payload),
        "tracked_bytes": attributable,
        "approx_bytes_per_entry_including_payload": round(attributable / entries, 2),
        "peak_bytes": peak,
    }


def contention_benchmark(
    *,
    threads: int,
    operations_per_thread: int,
    capacity: int,
) -> dict[str, Any]:
    def execute(cache: Any) -> float:
        barrier = threading.Barrier(threads)

        def worker(seed: int) -> None:
            rng = random.Random(seed)
            barrier.wait()
            for _ in range(operations_per_thread):
                key = rng.randrange(capacity * 2)
                if cache.get(key) is None:
                    cache.put(key, key)

        workers = [
            threading.Thread(target=worker, args=(index,))
            for index in range(threads)
        ]
        started = time.perf_counter()
        for worker_thread in workers:
            worker_thread.start()
        for worker_thread in workers:
            worker_thread.join()
        return time.perf_counter() - started

    total = threads * operations_per_thread
    exact = Cache[int, int](max_size=capacity)
    sharded = ShardedCache[int, int](max_size=capacity, shards=min(16, capacity))
    exact_seconds = execute(exact)
    sharded_seconds = execute(sharded)
    return {
        "threads": threads,
        "total_operations": total,
        "exact_ops_per_second": round(total / exact_seconds, 2),
        "sharded_ops_per_second": round(total / sharded_seconds, 2),
        "sharded_speedup": round(exact_seconds / sharded_seconds, 3),
        "note": "CPython thread results include GIL and lock overhead.",
    }


def run_suite(quick: bool) -> dict[str, Any]:
    operations = 40_000 if quick else 200_000
    capacity = 500 if quick else 1_000
    return {
        "environment": {
            "python": platform.python_version(),
            "implementation": platform.python_implementation(),
            "platform": platform.platform(),
            "processor": platform.processor(),
        },
        "throughput": throughput_benchmark(operations, capacity),
        "hit_rate": hit_rate_benchmark(operations, capacity // 2),
        "latency": latency_benchmark(20_000 if quick else 100_000, capacity),
        "memory": memory_benchmark(5_000 if quick else 25_000),
        "contention": contention_benchmark(
            threads=8,
            operations_per_thread=5_000 if quick else 20_000,
            capacity=capacity * 2,
        ),
    }


def print_report(results: dict[str, Any]) -> None:
    environment = results["environment"]
    print("PyCache benchmark suite")
    print("=" * 72)
    print(f"Python: {environment['python']} ({environment['implementation']})")
    print(f"Platform: {environment['platform']}")

    print("\nThroughput")
    print("-" * 72)
    for name, value in results["throughput"]["operations_per_second"].items():
        print(f"{name:<28} {value:>14,.0f} ops/s")

    print("\nHit rate")
    print("-" * 72)
    print(f"{'alpha':<8}{'LRU':>10}{'LFU':>10}{'W-LFU':>10}{'FIFO':>10}")
    for alpha, row in results["hit_rate"]["rates"].items():
        print(
            f"{alpha:<8}"
            f"{row['lru']:>10.1%}{row['lfu']:>10.1%}"
            f"{row['wlfu']:>10.1%}{row['fifo']:>10.1%}"
        )

    latency = results["latency"]
    print("\nCached-hit latency")
    print("-" * 72)
    print(
        f"mean={latency['mean_us']:.3f} us  p50={latency['p50_us']:.3f} us  "
        f"p95={latency['p95_us']:.3f} us  p99={latency['p99_us']:.3f} us"
    )

    memory = results["memory"]
    print("\nMemory")
    print("-" * 72)
    print(
        f"approximately {memory['approx_bytes_per_entry_including_payload']:.1f} "
        "tracked bytes per entry, including the shared 64-byte payload reference"
    )

    contention = results["contention"]
    print("\nEight-thread mixed workload")
    print("-" * 72)
    print(f"exact cache:   {contention['exact_ops_per_second']:,.0f} ops/s")
    print(f"sharded cache: {contention['sharded_ops_per_second']:,.0f} ops/s")
    print(f"speedup:       {contention['sharded_speedup']:.2f}x")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--quick", action="store_true", help="run a shorter suite")
    parser.add_argument("--json", type=Path, help="write machine-readable results")
    arguments = parser.parse_args()
    results = run_suite(arguments.quick)
    print_report(results)
    if arguments.json:
        arguments.json.parent.mkdir(parents=True, exist_ok=True)
        arguments.json.write_text(
            json.dumps(results, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"\nWrote {arguments.json}")


if __name__ == "__main__":
    main()
