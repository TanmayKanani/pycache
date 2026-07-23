# Design Decisions

## DD-001: Policies track keys only

**Decision:** keep values and TTL metadata outside policy objects.

**Reason:** new eviction algorithms should not require changes to storage,
loading, persistence or notification code.

## DD-002: Candidate lookup is non-mutating

**Decision:** `evict_candidate()` identifies a victim; `record_removal()` commits
the policy change.

**Reason:** storage removal and policy removal must succeed as one coordinated
operation. Mutating candidate lookup creates split-brain state on interruption.

## DD-003: Reads do not update the policy synchronously

**Decision:** buffer read events and replay them under maintenance.

**Reason:** a global LRU/LFU policy would otherwise serialize every read and
eliminate the value of entry-map striping.

**Tradeoff:** recency can be approximate when read events are dropped.

## DD-004: Generation-tag deferred events

**Decision:** buffer `(key, generation)` rather than only `key`.

**Reason:** prevents stale events from affecting a later incarnation of the same
key after remove/reinsert races.

## DD-005: Store-before-memory write-through

**Decision:** synchronous store mutation precedes memory mutation.

**Reason:** a store failure should not expose a value that was never persisted.

**Tradeoff:** store latency is paid on the serialized write path.

## DD-006: Listener execution outside locks

**Decision:** collect immutable removal events and dispatch later.

**Reason:** callbacks are untrusted user code. They can block, raise or re-enter
the cache and must not extend critical sections or deadlock.

## DD-007: Explicit write-behind crash window

**Decision:** write-behind is bounded and retrying, but not described as durable.

**Reason:** an in-memory queue cannot survive process failure. Correct design
states the boundary instead of implying an exactly-once guarantee it cannot
provide.

## DD-008: Synchronous-only decorator

**Decision:** reject coroutine functions.

**Reason:** async loading requires event-loop-aware locks, cancellation semantics
and careful cleanup. A partial wrapper would weaken the correctness story of the
synchronous package.
