# PyCache

**A pluggable, observable and thread-safe in-memory cache for Python.**

[![CI](https://github.com/TanmayKanani/pycache/actions/workflows/ci.yml/badge.svg)](https://github.com/TanmayKanani/pycache/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.10--3.13-blue.svg)](https://www.python.org/)
[![Coverage](https://img.shields.io/badge/coverage-91%25-brightgreen.svg)](VALIDATION_REPORT.md)
[![License](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

PyCache is designed as a serious systems and low-level-design project rather
than a dictionary wrapped in a class. Eviction, persistence, notifications,
statistics and concurrency are separated behind explicit interfaces, while the
cache facade coordinates their invariants.

```python
from pycache import CacheBuilder

cache = (
    CacheBuilder[str, dict[str, str]]()
    .max_size(10_000)
    .policy("lfu")
    .ttl(300)
    .on_removal(
        lambda key, value, cause: print(f"removed {key}: {cause.value}")
    )
    .build()
)

cache.put("user:42", {"name": "Ada"})
assert cache.get("user:42") == {"name": "Ada"}
print(cache.stats)
```

## Why PyCache exists

`functools.lru_cache` is the correct default when all you need is extremely fast
single-policy function memoization. PyCache targets a different problem:
applications that need policy choice, TTL, explicit invalidation, read-through
loading, backing stores, removal events, runtime statistics and concurrency
behaviour that can be inspected and defended.

| Capability | `functools.lru_cache` | PyCache |
|---|---:|---:|
| LRU | Yes | Yes |
| LFU / windowed LFU / FIFO | No | Yes |
| Per-entry TTL | No | Yes |
| Explicit key invalidation | Limited | Yes |
| Single-flight loading | No | Yes |
| Read/write-through stores | No | Yes |
| Write-behind persistence | No | Yes |
| Removal causes and listeners | No | Yes |
| Live hit/miss/load statistics | Basic | Detailed |
| Thread-safe cache facade | Yes | Yes |
| Approximate sharded mode | No | Yes |

## Core features

- **Four eviction strategies:** LRU, FIFO, O(1) LFU and aging/windowed LFU.
- **TTL:** default TTL, per-entry overrides, permanent entries and `touch()`.
- **Thread safety:** striped entry locks plus a deferred policy-access buffer.
- **ABA-safe deferred reads:** access events carry entry generations so a stale
  read cannot promote a removed-and-reinserted key.
- **Single-flight loading:** concurrent misses for one key invoke the loader once.
- **Backing stores:** in-memory and SQLite implementations with a clean contract.
- **Write modes:** strongly ordered synchronous write-through or bounded,
  coalescing write-behind.
- **Observability:** immutable statistics snapshots and reasoned removal events.
- **Zero runtime dependencies:** the core package uses only the standard library.
- **Typed package:** Python 3.10–3.13 with `py.typed` metadata.

## Installation

During development:

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
python -m pip install -e ".[dev,benchmark]"
```

After a PyPI release:

```bash
python -m pip install pycache
```

## Usage

### Direct cache construction

```python
from pycache import Cache, LFUPolicy

cache: Cache[str, int] = Cache(
    max_size=1_000,
    policy=LFUPolicy(),
    ttl=60,
    stripes=16,
)

cache.put("score", 99)
score = cache.get("score")
cache.invalidate("score")
```

### Function memoization

```python
from pycache import cached

@cached(max_size=2_000, policy="lfu", ttl=30)
def load_profile(user_id: int) -> dict[str, object]:
    return fetch_profile_from_database(user_id)

load_profile(42)
load_profile.cache_stats()
load_profile.invalidate(42)
load_profile.cache_clear()
```

The decorator intentionally supports synchronous functions only. An async API
would require cancellation and event-loop-specific single-flight semantics and
is kept out of the synchronous core rather than implemented incompletely.

### Single-flight loading

```python
value = cache.get_or_load("user:42", fetch_user)
```

If fifty threads miss on `user:42` simultaneously, one thread runs
`fetch_user`; the other forty-nine wait on that key only. User I/O never runs
under a global cache lock.

### Read-through and synchronous write-through

```python
from pycache import Cache, SQLiteStore

store = SQLiteStore("cache.db")
cache: Cache[str, object] = Cache(
    max_size=5_000,
    store=store,
    write_through=True,
)

cache.put("settings", {"theme": "dark"})
cache.clear()  # clears memory only; the durable value remains
settings = cache.get_or_load("settings", lambda _: load_fresh_settings())
```

Synchronous writes use **store-before-memory** ordering. A failed store write
leaves the in-memory value unchanged and raises `StoreWriteError`.

### Bounded write-behind

```python
from pycache import Cache, SQLiteStore, WriteBehindStore

store = WriteBehindStore(
    SQLiteStore("cache.db"),
    flush_interval=0.05,
    max_batch=256,
    max_pending=10_000,
)
cache = Cache(max_size=5_000, store=store, write_through=True)

cache.put("user:42", {"name": "Ada"})
store.flush(timeout=5)
cache.close()
```

Write-behind coalesces repeated writes to one key, applies backpressure instead
of dropping writes, retries transient failures and considers a flush complete
only when both pending and in-flight operations are empty.

### Custom policies

```python
from pycache import FIFOPolicy, register_policy

class MyPolicy(FIFOPolicy[str]):
    pass

register_policy("my_policy", MyPolicy)
```

The policy contract sees keys only:

```python
class EvictionPolicy:
    def record_access(self, key): ...
    def record_insert(self, key): ...
    def record_removal(self, key): ...
    def evict_candidate(self): ...
```

Values, TTL metadata, stores and listeners remain outside the policy layer.

## Algorithm and complexity table

| Policy | Hit | Insert | Victim lookup | Removal | Behaviour |
|---|---:|---:|---:|---:|---|
| LRU | O(1) | O(1) | O(1) | O(1) | Protects recently used keys |
| FIFO | O(1) | O(1) | O(1) | O(1) | Ignores read recency |
| LFU | O(1) | O(1) | O(1) | O(1) | Protects frequently used keys |
| Windowed LFU | Amortized O(1) | O(1) | O(1) | O(1) | Ages stale popularity |

LFU uses frequency buckets in a doubly linked list. The first bucket is always
the minimum frequency, and an `OrderedDict` provides LRU ordering inside a tie.
No heap update is required on every hit.

## Concurrency design

```mermaid
flowchart LR
    R[Reader] --> S[Key stripe]
    S --> D[Entry map]
    R --> B[Bounded read buffer]
    W[Writer] --> M[Maintenance lock]
    M --> B
    M --> P[Global eviction policy]
    M --> S
```

The mandatory lock order is:

```text
maintenance lock → key stripe
```

Readers never acquire the maintenance lock. They read under one stripe and
append `(key, generation)` to a bounded buffer. Writers drain that buffer before
choosing an eviction victim. The generation prevents an ABA race in which an
old read event accidentally changes the recency of a new entry using the same
key.

Listeners run after locks are released, so a callback may safely inspect or
re-enter the cache without deadlocking it.

For workloads that prefer lower coordination over exact global eviction,
`ShardedCache` owns independent policy and storage state per shard.

## Measured benchmark snapshot

Quick suite, CPython 3.13.5, Linux container, July 23, 2026. Re-run on your own
machine before using any number in a resume.

### Throughput

| Implementation | Operations/second |
|---|---:|
| `functools.lru_cache` | 15,221,192 |
| PyCache LRU | 374,295 |
| PyCache FIFO | 361,744 |
| PyCache LFU | 343,646 |
| PyCache windowed LFU | 331,469 |

The stdlib implementation is C-coded and should be dramatically faster. The
PyCache operation additionally checks TTL, records statistics and preserves
extension and concurrency seams. The comparison is included to state the cost,
not conceal it.

### Policy hit rate under Zipfian traffic

Capacity 250, 40,000 requests, 5,000 possible keys:

| Zipf α | LRU | LFU | Windowed LFU | FIFO |
|---:|---:|---:|---:|---:|
| 0.7 | 21.6% | 30.0% | 30.0% | 18.9% |
| 1.0 | 55.2% | 63.4% | 63.7% | 50.4% |
| 1.3 | 85.0% | 87.9% | 87.9% | 81.7% |

Additional local measurements:

- Cached-hit latency: **1.819 μs mean**, **27.732 μs p99**.
- Approximate tracked memory: **253.6 bytes per entry**, including the shared
  64-byte payload reference used by the benchmark.
- Eight-thread mixed workload: **78,889 ops/s exact cache** versus
  **164,634 ops/s sharded cache**, a **2.09×** local speedup.

See [`benchmarks/README.md`](benchmarks/README.md) and
[`docs/benchmarks.md`](docs/benchmarks.md) for methodology and limitations.

## Correctness guarantees

- Capacity is never exceeded on an observable completed write.
- A policy victim is non-mutating until the cache confirms removal.
- Policy keys and entry-map keys can be checked with `validate_invariants()`.
- Expiration is counted when an entry is actually removed, not on every stale
  observation.
- Stored `None` is distinguishable from a backing-store miss.
- Write-through failures do not mutate the in-memory tier.
- Accepted write-behind operations are not silently dropped.
- Single-flight load locks are reference-counted and removed after use.
- Removal callbacks do not execute under cache locks.

## Explicit non-goals

- PyCache is not a distributed cache server.
- The in-memory tier does not provide process-level durability.
- Write-behind has an unavoidable crash-loss window before persistence.
- `SQLiteStore` defaults to pickle for arbitrary Python objects; only use it
  with trusted database contents, or select `JsonSerializer`.
- Exact global LRU is intentionally not provided by `ShardedCache`.

## Development

```bash
python -m pytest
python -m pytest --cov=pycache --cov-report=term-missing
ruff check src tests benchmarks examples
mypy src/pycache
python -m build
python benchmarks/benchmark.py --quick
```

The repository currently contains **69 passing tests** and **91% measured
branch-aware coverage** in the supplied validation environment.

## Documentation

- [Architecture](docs/architecture.md)
- [Concurrency and lock ordering](docs/concurrency.md)
- [Eviction policies](docs/policies.md)
- [Backing stores and write modes](docs/stores.md)
- [Design decisions](docs/design-decisions.md)
- [Benchmark methodology](docs/benchmarks.md)
- [Interview guide](docs/interview-guide.md)
- [Resume guidance](RESUME_AND_INTERVIEW.md)

## License

MIT © 2026 Tanmay Kanani
