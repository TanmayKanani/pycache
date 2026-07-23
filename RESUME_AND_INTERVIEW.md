# Resume and Interview Positioning

## Resume bullets

Use measured values only after reproducing them on your own machine.

> **PyCache | Python, Multithreading, SQLite, PyPI**
>
> - Built a zero-dependency, thread-safe cache library with pluggable LRU, FIFO,
>   O(1) LFU and aging-LFU eviction, per-entry TTL, explicit invalidation and
>   observable hit/miss/load statistics.
> - Designed striped entry locking with bounded generation-tagged read buffers,
>   preventing stale ABA access events while keeping cache hits off the global
>   policy lock.
> - Implemented single-flight loading, store-before-memory write-through and a
>   bounded write-behind layer with coalescing, backpressure, retries and a
>   deadlock-safe flush lifecycle.
> - Validated 69 automated tests at 91% branch-aware coverage and measured
>   [replace with your reproduced throughput], [p99 latency] and policy hit-rate
>   differences under Zipfian traffic.

## Do not claim

- That the library is faster than `functools.lru_cache`.
- Exactly-once persistence from an in-memory write-behind queue.
- Distributed cache semantics.
- Benchmark numbers you did not reproduce.
- PyPI downloads before a public release has real downloads.

## Strong interview story

The highest-value story is not “I implemented LRU.” It is:

1. A global policy lock would erase the benefit of entry striping.
2. Reads therefore defer policy events.
3. Deferred events introduce an ABA race across remove/reinsert.
4. Generation tags prevent the stale event from promoting the new entry.
5. Writer paths drain events before eviction, preserving a current decision
   point without serializing every read.

A second strong story is the write-behind flush race:

1. The worker removes a batch from `pending` before applying it.
2. A naive `flush()` sees an empty queue and returns.
3. The delegate write is still in flight and may fail.
4. PyCache tracks `pending` and `inflight` separately, and flush completes
   only when both reach zero.
