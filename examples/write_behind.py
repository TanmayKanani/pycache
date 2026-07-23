from pycache import Cache, SQLiteStore, WriteBehindStore


store = WriteBehindStore(
    SQLiteStore("example-cache.db"),
    flush_interval=0.05,
    max_batch=100,
)
cache: Cache[str, object] = Cache(
    max_size=1_000,
    store=store,
    write_through=True,
)

for index in range(1_000):
    cache.put("latest", {"version": index})

assert store.flush(timeout=5)
cache.close()
