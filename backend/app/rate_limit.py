"""Limits how many new roasts one visitor can ask for."""

import time
from collections import deque
from datetime import UTC, datetime, timedelta
from ipaddress import ip_address, ip_network

WINDOW_SECONDS = 3600


class TooManyRequests(Exception):
    def __init__(self, retry_at: datetime):
        super().__init__("You've asked for a lot of new roasts in the last hour.")
        self.retry_at = retry_at


class RateLimiter:
    """Counts requests per visitor over the last hour.

    Kept in memory only, so addresses are never stored and a restart clears them.
    """

    def __init__(self, limit: int, clock=time.monotonic):
        self._limit = limit
        self._clock = clock
        self._requests: dict[str, deque[float]] = {}

    def add(self, address: str) -> None:
        """Count one request, or raise TooManyRequests if the limit is reached."""
        now = self._clock()
        self._forget_old(now)
        times = self._requests.setdefault(_visitor(address), deque())
        if len(times) >= self._limit:
            wait = timedelta(seconds=times[0] + WINDOW_SECONDS - now)
            raise TooManyRequests(datetime.now(UTC) + wait)
        times.append(now)

    def undo(self, address: str) -> None:
        """Give the last request back, when it failed through no fault of the visitor."""
        times = self._requests.get(_visitor(address))
        if times:
            times.pop()

    def _forget_old(self, now: float) -> None:
        for visitor, times in list(self._requests.items()):
            while times and times[0] <= now - WINDOW_SECONDS:
                times.popleft()
            if not times:
                del self._requests[visitor]


def _visitor(address: str) -> str:
    """One home or phone has a huge range of IPv6 addresses, so count it as one."""
    try:
        if ip_address(address).version == 6:
            return str(ip_network(f"{address}/64", strict=False))
    except ValueError:
        pass
    return address
