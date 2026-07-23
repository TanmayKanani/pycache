# Concurrency and Lock Ordering

## Why a single lock is insufficient

A coarse lock is simple and correct, but all reads serialize. Striping the entry
map helps only if reads also stop updating a global LRU/LFU structure directly.
Otherwise the policy lock becomes the new global bottleneck.

## Two-tier model

1. **Striped locks** guard entry-map access for a subset of keys.
2. **Maintenance lock** guards the global policy and cache-wide mutations.

The mandatory order is:

```text
maintenance → stripe
```

A code path must never hold a stripe and then wait for maintenance. Eviction
already holds maintenance before it selects and locks a victim stripe; reversing
the order elsewhere would create an ABBA deadlock.

## Deferred reads

A hit performs:

1. Lock one key stripe.
2. Read and validate the entry.
3. Unlock the stripe.
4. Append `(key, generation)` to a bounded, thread-striped buffer.

Writers drain the buffer under maintenance before selecting a victim. A full or
contended read buffer drops the policy event instead of blocking the reader. The
value remains correct; only eviction precision may be slightly stale. Dropped
events are counted in statistics.

## ABA protection

Without generations, this race is possible:

```text
Reader sees key A
Writer removes A
Writer inserts a new A
Reader's delayed access event arrives
New A is promoted by an access that belonged to old A
```

Every entry has a generation. The deferred event is applied only when the
current key generation matches. This prevents stale access events from changing
a new entry's recency.

## Expiration

Readers cannot delete an expired entry because deletion mutates the global
policy. They place the key in a deduplicated pending-expiry set and report a
miss. The next maintenance pass removes it and emits exactly one expiration.

## Single-flight loading

`get_or_load()` maintains one short-lived lock per missing key. Loaders execute
outside cache locks, so slow I/O for one key does not block unrelated keys. The
lock registry is reference-counted and cleaned after the last waiter exits.

## Listener safety

Removal events are collected while locks are held and dispatched afterwards.
This permits a listener to inspect or re-enter the cache and prevents callback
latency from extending critical sections.

## Sharded mode

`ShardedCache` uses independent caches and policies. It removes global policy
coordination at the price of approximate aggregate eviction. It is suitable when
hash distribution is good and throughput matters more than exact cross-shard
recency.
