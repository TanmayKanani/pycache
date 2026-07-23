from pycache import Cache, FIFOPolicy, register_policy


class QueuePolicy(FIFOPolicy[str]):
    """Example third-party policy using the built-in contract."""


register_policy("queue", QueuePolicy)
cache: Cache[str, int] = Cache(max_size=2, policy=QueuePolicy())
cache.put("a", 1)
cache.put("b", 2)
cache.put("c", 3)
assert "a" not in cache
