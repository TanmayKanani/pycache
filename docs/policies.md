# Eviction Policies

## Contract

Policies track keys only. `evict_candidate()` does not mutate state; the cache
calls `record_removal()` only after the entry has actually been removed.

This split prevents policy and storage state from diverging when an eviction is
interrupted.

## LRU

`OrderedDict` provides O(1) insertion, membership and `move_to_end`. The first
key is the least recently used.

Strength: adapts quickly to changing recency.

Weakness: a scan larger than the cache can evict useful hot entries.

## FIFO

Uses the same structure as LRU, but hits do not reorder keys.

Strength: minimal policy work and predictable insertion-order eviction.

Weakness: ignores access frequency and recency after insertion.

## LFU

Keys are stored in frequency buckets arranged in ascending order through a
doubly linked list:

```text
head ↔ [1: a,b] ↔ [2: c] ↔ [7: d] ↔ tail
```

- The first bucket contains the eviction frequency.
- A hit moves a key from frequency `f` to `f + 1` next to its current bucket.
- Empty buckets unlink in O(1).
- `OrderedDict` within a bucket supplies LRU tie-breaking.

This avoids an O(n) minimum scan and avoids heap reordering on every hit.

## Windowed LFU

Classic LFU remembers early popularity forever. Windowed LFU periodically
halves frequencies. The decay interval is at least the number of tracked keys,
which amortizes the O(n) rebuild across enough accesses.

The rebuild traverses current eviction order so LRU tie ordering survives
frequency decay.

## Selecting a policy

| Workload | Suggested policy |
|---|---|
| Recently accessed objects are likely to be reused | LRU |
| Stable hot set with skewed traffic | LFU |
| Traffic popularity changes over time | Windowed LFU |
| Reads should not affect retention | FIFO |

Policy choice should be supported by hit-rate measurements on representative
traffic, not by throughput alone.
