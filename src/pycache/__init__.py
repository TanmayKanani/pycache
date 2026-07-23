"""PyCache: pluggable, observable, thread-safe caching for Python."""

from .builder import CacheBuilder
from .concurrency import ReadBuffer, ShardedCache, StripedLock
from .core import Cache, CacheEntry, CacheStats, StatsSnapshot
from .decorators import cached
from .exceptions import (
    CacheClosedError,
    PyCacheError,
    CacheInvariantError,
    StoreClosedError,
    StoreError,
    StoreReadError,
    StoreWriteError,
)
from .listeners import (
    CallbackRemovalListener,
    LoggingRemovalListener,
    RemovalCause,
    RemovalEvent,
    RemovalListener,
)
from .policies import (
    EvictionPolicy,
    FIFOPolicy,
    LFUPolicy,
    LRUPolicy,
    WindowedLFUPolicy,
    available_policies,
    create_policy,
    register_policy,
    unregister_policy,
)
from .stores import (
    BackingStore,
    DictStore,
    JsonSerializer,
    NullStore,
    PickleSerializer,
    SQLiteStore,
    Serializer,
    WriteBehindStore,
)

__version__ = "0.1.0"

__all__ = [
    "BackingStore",
    "Cache",
    "CacheBuilder",
    "CacheClosedError",
    "CacheEntry",
    "PyCacheError",
    "CacheInvariantError",
    "CacheStats",
    "CallbackRemovalListener",
    "DictStore",
    "EvictionPolicy",
    "FIFOPolicy",
    "JsonSerializer",
    "LFUPolicy",
    "LRUPolicy",
    "LoggingRemovalListener",
    "NullStore",
    "PickleSerializer",
    "ReadBuffer",
    "RemovalCause",
    "RemovalEvent",
    "RemovalListener",
    "SQLiteStore",
    "Serializer",
    "ShardedCache",
    "StatsSnapshot",
    "StoreClosedError",
    "StoreError",
    "StoreReadError",
    "StoreWriteError",
    "StripedLock",
    "WindowedLFUPolicy",
    "WriteBehindStore",
    "__version__",
    "available_policies",
    "cached",
    "create_policy",
    "register_policy",
    "unregister_policy",
]
