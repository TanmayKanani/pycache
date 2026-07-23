# Interview Guide

## Thirty-second explanation

> PyCache is a zero-dependency Python cache library with pluggable LRU, FIFO,
> O(1) LFU and aging LFU policies. The main design challenge was preserving a
> global eviction policy without serializing every read, so reads use striped
> entry locks and defer generation-tagged policy events. It also implements
> single-flight loading, synchronous write-through, bounded write-behind,
> SQLite persistence, metrics and removal listeners outside locks.

## Questions you should be able to answer

### Why not update LRU on every `get()`?

The eviction order is global mutable state. Locking it on each read would make it
the bottleneck after striping the entry map. Deferred events move policy work to
the write/maintenance path.

### What correctness is lost when an access event is dropped?

Only eviction precision. The returned value, TTL and size bound remain correct.
The policy may treat one recently accessed key as slightly older.

### Why add generations to read events?

A key can be removed and reinserted before a buffered event is replayed. The
generation prevents the old event from promoting the new entry.

### How is LFU O(1)?

Frequency buckets are nodes in an ascending doubly linked list. Each key points
to its bucket. A hit moves it to the adjacent `f+1` bucket, and the first bucket
always contains the victim frequency.

### Why does `evict_candidate()` not remove the key itself?

The cache must coordinate map and policy mutation. If candidate lookup removed
policy state before the map mutation succeeded, the two structures could
silently diverge.

### What does write-through guarantee?

Store-before-memory ordering: if the store fails, the in-memory mutation does
not happen. It does not make the cache distributed or transactional with an
external application database.

### Is write-behind durable?

Not across process crashes. It guarantees bounded memory, no silent dropping of
accepted operations during normal execution, retries, coalescing and a stable
flush. Durable queues require an external log or broker.

### Why are listeners outside locks?

They are user code and may block, raise or call the cache again. Running them
inside locks creates latency amplification and re-entrancy/deadlock risks.

### Why is `ShardedCache` approximate?

Each shard owns its own policy and capacity. The globally oldest key can survive
while another shard evicts a newer key, but the design avoids global policy
coordination.

## Whiteboard extensions

Be prepared to discuss:

- Weighted entries and maximum total weight.
- Refresh-after-write versus expire-after-write.
- Async loading and cancellation.
- Redis as a distributed backing store.
- Admission filtering such as TinyLFU.
- Background expiration using a timing wheel or expiry heap.
- Persistence through a durable write-ahead log.
