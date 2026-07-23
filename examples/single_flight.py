from __future__ import annotations

import threading
import time

from pycache import Cache


cache: Cache[str, str] = Cache(max_size=10)
loader_calls = 0
lock = threading.Lock()
barrier = threading.Barrier(20)


def load_user(_: str) -> str:
    global loader_calls
    with lock:
        loader_calls += 1
    time.sleep(0.1)
    return "Ada"


def worker() -> None:
    barrier.wait()
    assert cache.get_or_load("user:42", load_user) == "Ada"


threads = [threading.Thread(target=worker) for _ in range(20)]
for thread in threads:
    thread.start()
for thread in threads:
    thread.join()

print(f"loader calls: {loader_calls}")  # 1
