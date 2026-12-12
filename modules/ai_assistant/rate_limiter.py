"""Per-user sliding-window rate limiter for the AI Assistant chat endpoint."""

import threading
import time
from collections import defaultdict
from typing import Callable, Dict, List

from fastapi import status

import settings
from modules.ai_assistant.validators import (
    CODE_RATE_LIMIT_EXCEEDED,
    MSG_RATE_LIMIT_EXCEEDED,
    coded_error,
)


class AiAssistantRateLimiter:
    def __init__(
        self,
        max_requests: int = 20,
        window_seconds: int = 60,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._clock = clock
        self._lock = threading.Lock()
        self._requests: Dict[int, List[float]] = defaultdict(list)

    def check(self, user_id: int) -> None:
        now = self._clock()
        window_start = now - self.window_seconds
        with self._lock:
            recent = [t for t in self._requests[user_id] if t > window_start]
            if not recent:
                self._requests.pop(user_id, None)
            if len(recent) >= self.max_requests:
                retry_after = max(1, int(recent[0] - window_start) + 1)
                raise coded_error(
                    status.HTTP_429_TOO_MANY_REQUESTS,
                    CODE_RATE_LIMIT_EXCEEDED,
                    MSG_RATE_LIMIT_EXCEEDED,
                    headers={"Retry-After": str(retry_after)},
                )
            recent.append(now)
            self._requests[user_id] = recent
            self._prune_stale(now)

    def _prune_stale(self, now: float) -> None:
        if len(self._requests) < 512:
            return
        window_start = now - self.window_seconds
        stale = [uid for uid, ts in self._requests.items() if not ts or ts[-1] <= window_start]
        for uid in stale:
            self._requests.pop(uid, None)

    def reset_all(self) -> None:
        with self._lock:
            self._requests.clear()


ai_assistant_limiter = AiAssistantRateLimiter(
    max_requests=settings.AI_ASSISTANT_RATE_LIMIT_MAX_REQUESTS,
    window_seconds=settings.AI_ASSISTANT_RATE_LIMIT_WINDOW_SECONDS,
)
