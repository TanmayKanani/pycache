# Validation Report

**Project:** PyCache 0.1.0  
**Validation date:** July 23, 2026  
**Local interpreter:** CPython 3.13.5  
**Local platform:** Linux x86_64 container

## Scope of the rebuild

The uploaded archive contained a cache project nested inside another archive,
plus duplicate standalone source files. The rebuild produced one clean package
and removed ambiguous duplicate entry points.

Major correctness changes:

- Renamed the import package from the generic `pycache` name to `pycache`.
- Reworked listener delivery so callbacks never execute under cache locks.
- Added generation-tagged buffered reads to prevent remove/reinsert ABA races.
- Deduplicated pending expirations and count expiration only on actual removal.
- Added store defaults so stored `None` is different from a store miss.
- Changed synchronous write-through to store-before-memory ordering.
- Prevented a failed write-through save or delete from mutating memory.
- Fixed write-behind flush completion by tracking in-flight operations.
- Added bounded backpressure to both save and delete operations.
- Added retry backoff and stale-failure suppression for write-behind.
- Fixed windowed LFU decay so LRU tie order survives the rebuild.
- Fixed builder reuse so mutable policy/store objects cannot be shared silently.
- Distributed sharded capacity exactly across non-divisible shard counts.
- Added deterministic clock injection to eliminate sleep-based TTL tests.

## Automated tests

```text
69 passed
```

Covered areas include:

- LRU, FIFO, LFU and windowed LFU contracts.
- Randomized LFU churn and policy-map invariant checks.
- Default and per-entry TTL, touch and purge behaviour.
- Expiration counting and expired-victim classification.
- Cached `None` values.
- Single-flight loading under a 30-thread stampede.
- Loader failures and backing-store failures.
- Store-before-memory write-through consistency.
- SQLite round trips, JSON serialization and multithreaded access.
- Write-behind coalescing, backpressure, retries and stable flush.
- Listener failure isolation and listener re-entry.
- Mixed concurrent put/get/invalidate/maintenance operations.
- ABA regression for stale generation access events.
- Sharded capacity, statistics and single-flight loading.
- Decorator and builder APIs.

The concurrency and invariant suites were also run **10 consecutive times**
without a hang or invariant failure.

## Coverage

Branch-aware coverage command:

```bash
pytest --cov=pycache --cov-report=term-missing --cov-fail-under=90
```

Measured result:

```text
91.41% total coverage
```

The configured CI threshold is 90%.

## Packaging

Completed locally:

- Editable installation using the PEP 517 setuptools backend.
- Wheel build.
- Source distribution build.
- Wheel installation into an isolated target directory.
- Import and functional smoke test from the installed wheel.
- Verification that the wheel contains `py.typed`.
- Python bytecode compilation of source, tests, examples and benchmarks.

Artifacts:

```text
pycache-0.1.0-py3-none-any.whl
pycache-0.1.0.tar.gz
```

## Example validation

Executed successfully:

- Basic builder usage.
- Twenty-thread single-flight example; loader executed once.
- Custom policy registration example.
- SQLite write-behind example in a temporary directory.

## Benchmark snapshot

Quick benchmark suite results from the local validation environment:

| Measurement | Result |
|---|---:|
| `functools.lru_cache` | 15,221,192 ops/s |
| PyCache LRU | 374,295 ops/s |
| PyCache LFU | 343,646 ops/s |
| PyCache FIFO | 361,744 ops/s |
| PyCache windowed LFU | 331,469 ops/s |
| Cached-hit mean | 1.819 μs |
| Cached-hit p99 | 27.732 μs |
| Approximate tracked bytes/entry | 253.6 |
| Exact cache, 8 threads | 78,889 ops/s |
| Sharded cache, 8 threads | 164,634 ops/s |

Machine-readable results are stored in
`benchmarks/results/reference-cpython313-linux.json`.

These are environment-specific observations, not universal claims.

## Checks delegated to GitHub Actions

The local environment did not contain Ruff, Mypy, Twine or the `build` package,
and its package index could not supply them. The repository configures these
checks in CI:

- Ruff linting.
- Mypy type checking.
- `python -m build`.
- Twine metadata validation.
- Tests on Python 3.10, 3.11, 3.12 and 3.13.
- Platform tests on Windows and macOS.

Do not publish version 0.1.0 until those GitHub Actions jobs are green.

## Remaining explicit boundaries

- Write-behind cannot survive process failure before delegate persistence.
- Pickle-backed SQLite data must be trusted.
- Sharded eviction is approximate across shards.
- CPython thread benchmarks are influenced by the GIL.
- The synchronous decorator intentionally rejects coroutine functions.
