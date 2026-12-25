"""Small single-process abuse guard; use a shared gateway limiter in production."""
import threading
import time
from collections import deque


class RateLimiter:
    def __init__(self, clock=time.monotonic, max_keys=4096):
        self.clock = clock
        self.max_keys = max_keys
        self.lock = threading.Lock()
        self.events = {}

    def allow(self, key, limit, window=60):
        now = self.clock()
        with self.lock:
            if key not in self.events and len(self.events) >= self.max_keys:
                self.events = {k: q for k, q in self.events.items() if q and q[-1] > now-window}
                if len(self.events) >= self.max_keys:
                    return False
            queue = self.events.setdefault(key, deque())
            while queue and queue[0] <= now-window:
                queue.popleft()
            if len(queue) >= limit:
                return False
            queue.append(now)
            return True
