# Architecture

## Objective

PyCache separates four kinds of change that are often mixed together in a
single cache class:

1. **Admission and eviction:** which key should leave?
2. **Storage:** where does a value live beyond memory?
3. **Coordination:** how do concurrent readers and writers preserve invariants?
4. **Observation:** what metrics and removal events should be emitted?

The facade owns orchestration, not strategy-specific branches.

## Component diagram

```mermaid
classDiagram
    class Cache {
      +get(key, default)
      +put(key, value, ttl)
      +get_or_load(key, loader)
      +invalidate(key)
      +resize(max_size)
      +maintenance()
      +validate_invariants()
    }

    class EvictionPolicy {
      <<interface>>
      +record_access(key)
      +record_insert(key)
      +record_removal(key)
      +evict_candidate() key
    }

    class BackingStore {
      <<interface>>
      +load(key, default)
      +save(key, value)
      +delete(key)
      +close()
    }

    class RemovalListener {
      <<interface>>
      +on_removal(key, value, cause)
    }

    class CacheStats
    class StripedLock
    class ReadBuffer

    Cache --> EvictionPolicy
    Cache --> BackingStore
    Cache --> RemovalListener
    Cache --> CacheStats
    Cache --> StripedLock
    Cache --> ReadBuffer
```

## Responsibility boundaries

### Cache

- Owns the entry map and size bound.
- Enforces lock ordering.
- Validates TTL and lifecycle.
- Coordinates policy events with actual map changes.
- Runs read-through and single-flight loading.
- Dispatches listeners after releasing locks.

### EvictionPolicy

- Tracks keys only.
- Never sees values, entries, expiry timestamps or backing stores.
- Returns a non-mutating candidate.
- Maintains its own ordering and complexity promises.

### BackingStore

- Distinguishes a missing key from a stored `None` through an explicit default.
- Does not decide whether an item should be cached.
- Exposes synchronous primitives; asynchronous behaviour is a decorator store.

### WriteBehindStore

- Wraps any backing store.
- Coalesces operations by key.
- Bounds memory and applies producer backpressure.
- Tracks pending and in-flight work separately.
- Retries failed operations without overwriting newer operations.

### Listeners and statistics

These are side channels. A broken listener increments `listener_failures` but
cannot make an otherwise successful cache operation fail.

## Main write sequence

```mermaid
sequenceDiagram
    participant Caller
    participant Cache
    participant Store
    participant Policy
    participant Listener

    Caller->>Cache: put(key, value)
    Cache->>Cache: acquire maintenance then stripe
    Cache->>Cache: drain deferred reads
    opt synchronous write-through
      Cache->>Store: save(key, value)
      Store-->>Cache: success
    end
    alt cache full
      Cache->>Policy: evict_candidate()
      Policy-->>Cache: victim
      Cache->>Cache: remove victim
      Cache->>Policy: record_removal(victim)
    end
    Cache->>Policy: record_insert/access(key)
    Cache->>Cache: release all locks
    Cache->>Listener: removal events
    Cache-->>Caller: return
```

## Invariants

At every completed mutation:

- `set(policy_keys) == set(entry_map_keys)`.
- `physical_size <= max_size`.
- Every entry has a unique, monotonically increasing generation.
- A write-through mutation updates the store before memory.
- Listener execution occurs outside cache locks.

`validate_invariants()` provides an executable check for the first invariant.
