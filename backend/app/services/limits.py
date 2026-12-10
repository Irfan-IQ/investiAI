"""Per-process API and model quotas."""

from __future__ import annotations

import time
from collections import deque
from threading import Lock
from typing import Callable


class ResearchLimits:
    def __init__(self, *, per_minute: int, concurrent: int, clock: Callable[[], float] = time.monotonic) -> None:
        if per_minute < 1 or concurrent < 1:
            raise ValueError("research limits must be positive")
        self.per_minute, self.concurrent, self.clock = per_minute, concurrent, clock
        self._lock = Lock()
        self._visits: dict[str, deque[float]] = {}
        self._inflight: set[str] = set()

    def allow_request(self, client: str) -> bool:
        now = self.clock()
        with self._lock:
            if len(self._visits) >= 10_000 and client not in self._visits:
                expired = [key for key, times in self._visits.items() if not times or now - times[-1] >= 60]
                for key in expired:
                    del self._visits[key]
                if len(self._visits) >= 10_000:
                    self._visits.pop(next(iter(self._visits)))
            visits = self._visits.setdefault(client, deque())
            while visits and now - visits[0] >= 60:
                visits.popleft()
            if len(visits) >= self.per_minute:
                return False
            visits.append(now)
            return True

    def enter(self, key: str) -> str | None:
        with self._lock:
            if key in self._inflight:
                return "duplicate_research"
            if len(self._inflight) >= self.concurrent:
                return "research_capacity_exceeded"
            self._inflight.add(key)
            return None

    def leave(self, key: str) -> None:
        with self._lock:
            self._inflight.discard(key)


class LLMRequestBudget:
    def __init__(self, per_hour: int, clock: Callable[[], float] = time.monotonic) -> None:
        if per_hour < 1:
            raise ValueError("LLM budget must be positive")
        self.per_hour, self.clock = per_hour, clock
        self._lock = Lock()
        self._requests: deque[float] = deque()

    def reserve(self) -> bool:
        now = self.clock()
        with self._lock:
            while self._requests and now - self._requests[0] >= 3600:
                self._requests.popleft()
            if len(self._requests) >= self.per_hour:
                return False
            self._requests.append(now)
            return True
