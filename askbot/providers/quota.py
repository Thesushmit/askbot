"""Per-instance "out of quota until" cache. Best effort on serverless."""

import time
from collections.abc import Callable


class QuotaCache:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._until: dict[str, float] = {}

    def mark_exhausted(self, key: str, seconds: float) -> None:
        self._until[key] = self._clock() + seconds

    def is_exhausted(self, key: str) -> bool:
        until = self._until.get(key)
        if until is None:
            return False
        if self._clock() >= until:
            del self._until[key]
            return False
        return True
