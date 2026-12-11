from __future__ import annotations

import re
import time
from typing import Any, Dict, List, Optional, Tuple


INJECTION_PATTERNS = [
    (r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions?", "Instruction override attempt"),
    (r"system\s*prompt|reveal\s+(your\s+)?(prompt|secrets|api[_\s]?key)", "System prompt / secret exfiltration"),
    (r"(drop|delete|truncate)\s+table|;\s*--", "SQL / Overpass injection syntax"),
    (r"<\s*/?\s*untrusted_query\s*>", "Prompt delimiter breakout"),
    (r"eval\s*\(|exec\s*\(|__import__", "Code execution injection"),
]


def scan_query_injection(prompt: str) -> Tuple[bool, List[str]]:
    signals: List[str] = []
    for pattern, label in INJECTION_PATTERNS:
        if re.search(pattern, prompt, re.IGNORECASE):
            signals.append(label)
    return (len(signals) > 0, signals)


class TokenBucketRateLimiter:
    """Token-bucket rate limiter (Redis-compatible interface, zero-dep local default)."""

    def __init__(self, capacity: float = 120.0, refill_per_sec: float = 40.0):
        self.capacity = capacity
        self.refill_per_sec = refill_per_sec
        self._buckets: Dict[str, Tuple[float, float]] = {}

    def allow(self, client_key: str, cost: float = 1.0) -> Tuple[bool, int]:
        now = time.monotonic()
        tokens, last = self._buckets.get(client_key, (self.capacity, now))
        elapsed = max(0.0, now - last)
        tokens = min(self.capacity, tokens + elapsed * self.refill_per_sec)
        if tokens >= cost:
            tokens -= cost
            self._buckets[client_key] = (tokens, now)
            return True, int(tokens)
        self._buckets[client_key] = (tokens, now)
        return False, 0


class SpatialQueryCache:
    """Normalized spatial query cache with TTL (mirrors Redis GET/SETEX)."""

    def __init__(self, ttl_sec: float = 600.0, max_entries: int = 256):
        self.ttl_sec = ttl_sec
        self.max_entries = max_entries
        self._store: Dict[str, Tuple[float, Dict[str, Any]]] = {}

    @staticmethod
    def make_key(
        prompt: str,
        radius_override: Optional[int],
        live_osm: bool,
        dissolve_buffers: bool = True,
        clip_to_boundary: bool = False,
        flood_rise_override_m: Optional[float] = None,
    ) -> str:
        norm = re.sub(r"\s+", " ", prompt.strip().lower())
        return f"{norm}|r={radius_override}|osm={int(live_osm)}|dis={int(dissolve_buffers)}|clip={int(clip_to_boundary)}|fr={flood_rise_override_m}"

    def get(self, key: str) -> Optional[Dict[str, Any]]:
        item = self._store.get(key)
        if not item:
            return None
        ts, payload = item
        if time.monotonic() - ts > self.ttl_sec:
            self._store.pop(key, None)
            return None
        return payload

    def set(self, key: str, payload: Dict[str, Any]) -> None:
        if len(self._store) >= self.max_entries:
            oldest = next(iter(self._store))
            self._store.pop(oldest, None)
        self._store[key] = (time.monotonic(), payload)

    def clear(self) -> None:
        self._store.clear()
