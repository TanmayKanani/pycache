# Backing Stores and Write Modes

## BackingStore contract

```python
load(key, default)
save(key, value)
delete(key)
close()
```

Passing a unique default allows the cache to distinguish a missing key from a
stored `None` value.

## DictStore

A small thread-safe backing store for tests, examples and multi-tier in-process
caching. It supports arbitrary Python keys and values.

## SQLiteStore

Features:

- Per-thread file connections.
- WAL mode and busy timeout for file databases.
- A shared locked connection for `:memory:`.
- Configurable key and value serializers.
- Safe close from the owning process.

The default `PickleSerializer` supports arbitrary Python objects but must only
read trusted database contents. `JsonSerializer` is safer for JSON-compatible
values and portable storage.

## Read-through

`get_or_load()` checks memory, then the backing store, then the user loader.
Store hits are inserted into memory without redundantly saving back to the same
store.

## Synchronous write-through

With `write_through=True`, store mutation happens before memory mutation while
the write path holds maintenance and the key stripe.

Advantages:

- A failed store operation leaves memory unchanged.
- The store and cache preserve mutation order.

Costs:

- Store latency extends the writer critical section.
- Writers are serialized by the global policy maintenance lock.

Readers for unrelated stripes can continue.

## Write-behind

`WriteBehindStore` wraps another store and turns `save`/`delete` into bounded
queued operations.

Properties:

- Repeated writes to one key coalesce to the final value.
- A later delete supersedes an earlier save.
- New keys block when `max_pending` is reached; accepted writes are not dropped.
- Failed operations are requeued unless a newer operation for that key exists.
- `flush()` waits for both queued and currently executing operations.
- `close()` stops accepting writes, flushes accepted work and then stops.

Tradeoff: the queue is in process memory. A process crash can lose accepted work
that has not yet reached the delegate. Use synchronous write-through when that
window is unacceptable.
