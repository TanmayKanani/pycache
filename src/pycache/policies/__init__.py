from .base import EvictionPolicy
from .lfu import LFUPolicy, WindowedLFUPolicy
from .recency import FIFOPolicy, LRUPolicy
from .registry import (
    PolicyFactory,
    available_policies,
    create_policy,
    register_policy,
    unregister_policy,
)

__all__ = [
    "EvictionPolicy",
    "FIFOPolicy",
    "LFUPolicy",
    "LRUPolicy",
    "PolicyFactory",
    "WindowedLFUPolicy",
    "available_policies",
    "create_policy",
    "register_policy",
    "unregister_policy",
]
