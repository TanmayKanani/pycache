# Benchmark Methodology

## Principles

Benchmarks answer separate questions:

- **Operation throughput:** what abstraction cost is introduced?
- **Tail latency:** are rare slow cache hits visible?
- **Hit rate:** does the policy reduce misses on skewed traffic?
- **Memory:** how much tracked allocation is associated with entries?
- **Contention:** does sharding reduce coordination cost?

A single operations-per-second number cannot answer all five.

## Reproduction

```bash
PYTHONPATH=src python benchmarks/benchmark.py --quick
PYTHONPATH=src python benchmarks/benchmark.py \
  --json benchmarks/results/latest.json
```

## Local validation snapshot

Environment:

- CPython 3.13.5
- Linux 6.12 x86_64 container
- July 23, 2026

Quick-suite results:

| Metric | Result |
|---|---:|
| PyCache LRU | 374,295 ops/s |
| PyCache LFU | 343,646 ops/s |
| PyCache FIFO | 361,744 ops/s |
| Cached-hit mean | 1.819 μs |
| Cached-hit p99 | 27.732 μs |
| Tracked bytes/entry | 253.6 |
| Exact cache, 8 threads | 78,889 ops/s |
| Sharded cache, 8 threads | 164,634 ops/s |

The stdlib baseline reached 15.2M operations/second because it is C-coded and
implements a narrower feature set. PyCache should not claim raw speed parity.

## Hit-rate workload

The benchmark samples keys from a Zipf distribution. Uniform random access makes
most policies look similarly poor and does not represent the hot-key skew that
usually motivates caching.

## Limitations

- CPython threads are affected by the GIL.
- `tracemalloc` measures Python-tracked allocations, not total process RSS.
- Best-of-three throughput reduces noise but can favour warm-cache conditions.
- Container scheduling can distort p99 latency.
- Results must be rerun on the machine and Python version used for any published
  claim.
