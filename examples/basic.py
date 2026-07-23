from pycache import CacheBuilder


cache = (
    CacheBuilder[str, dict[str, str]]()
    .max_size(100)
    .policy("lfu")
    .ttl(60)
    .build()
)

cache.put("user:42", {"name": "Ada"})
print(cache.get("user:42"))
print(cache.stats)
