# Changelog

All notable changes are documented here.

## [0.1.0] - 2026-07-23

### Added

- LRU, FIFO, O(1) LFU and windowed LFU policies.
- Default and per-entry TTL with `touch()` and explicit purging.
- Striped entry locking and bounded deferred read events.
- Generation-tagged read events to prevent ABA recency corruption.
- Single-flight `get_or_load()`.
- In-memory and SQLite backing stores.
- Synchronous store-before-memory write-through.
- Bounded, coalescing and retrying write-behind.
- Removal listeners outside locks.
- Detailed statistics and invariant validation.
- Function memoization decorator and fluent builder.
- Exact cache and approximate sharded cache.
- CI, release automation, benchmarks and design documentation.
