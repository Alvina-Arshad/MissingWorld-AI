"""HTTP hardening: Content-Security-Policy, per-client rate limits and a global cap on
in-flight solver requests.

Client identity. The session header is the primary key. The network address is used as a
second key only when it can be trusted: by default the socket peer; behind Render's proxy
(MW_TRUST_PROXY=1) the right-most X-Forwarded-For entry, which the proxy appends and the client
cannot forge. The left-most entries are client-supplied and are never used.
"""
from __future__ import annotations

import asyncio
import os
import threading
import time
from collections import deque

CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; "
       "connect-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'self'; form-action 'self'")
# Swagger UI (/api/docs) loads its assets from a CDN; it gets its own, narrower exception.
CSP_DOCS = ("default-src 'self'; script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
            "img-src 'self' data: https://fastapi.tiangolo.com; object-src 'none'; frame-ancestors 'self'")

HEAVY_PREFIXES = ("/api/multiclaim/solve", "/api/adversarial", "/api/decision", "/api/sensitivity", "/api/certificates/", "/api/investigations/",
                  "/api/compiler/", "/api/analysis", "/api/optimizer", "/api/builder/", "/api/repair", "/api/arena/run", "/api/reliability/run",
                  "/api/replay/", "/api/report", "/api/export/", "/api/agent/", "/api/ai/",
                  "/api/datasets", "/api/documents")


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


class Limits:
    def __init__(self):
        self.per_minute = _int("MW_RATE_PER_MINUTE", 240)          # heavy requests per client key per minute
        self.max_inflight = _int("MW_MAX_INFLIGHT", 12)             # heavy requests in progress, server-wide
        self.queue_seconds = float(os.environ.get("MW_QUEUE_SECONDS", "20"))   # how long a request may wait for a slot
        self.trust_proxy = os.environ.get("MW_TRUST_PROXY", "0") == "1"
        self._hits: dict[str, deque] = {}
        self._lock = threading.Lock()
        self.inflight = 0

    def client_keys(self, headers, peer: str | None) -> list[str]:
        keys = []
        sid = headers.get("x-mw-session")
        if sid and 8 <= len(sid) <= 64 and sid.replace("-", "").isalnum():
            keys.append("s:" + sid)
        ip = peer
        if self.trust_proxy:
            xff = [x.strip() for x in (headers.get("x-forwarded-for") or "").split(",") if x.strip()]
            if xff:
                ip = xff[-1]
        if ip:
            keys.append("ip:" + ip)
        return keys

    def allow(self, keys: list[str]) -> tuple[bool, int]:
        """Sliding one-minute window per key. Returns (allowed, retry_after_seconds)."""
        if self.per_minute <= 0:
            return True, 0
        now = time.monotonic()
        with self._lock:
            if len(self._hits) > 20000:          # memory guard
                self._hits = {k: v for k, v in self._hits.items() if v and now - v[-1] < 60}
            for k in keys:
                q = self._hits.setdefault(k, deque())
                while q and now - q[0] >= 60:
                    q.popleft()
                limit = self.per_minute * (4 if k.startswith("ip:") else 1)    # an address may carry several sessions
                if len(q) >= limit:
                    return False, max(1, int(60 - (now - q[0])) + 1)
            for k in keys:
                self._hits[k].append(now)
        return True, 0

    def enter(self) -> bool:
        with self._lock:
            if self.max_inflight > 0 and self.inflight >= self.max_inflight:
                return False
            self.inflight += 1
            return True

    async def acquire(self) -> bool:
        """Wait (without blocking the event loop) up to queue_seconds for a free slot."""
        deadline = time.monotonic() + self.queue_seconds
        while not self.enter():
            if time.monotonic() >= deadline:
                return False
            await asyncio.sleep(0.02)
        return True

    def leave(self) -> None:
        with self._lock:
            self.inflight = max(0, self.inflight - 1)


LIMITS = Limits()


def is_heavy(method: str, path: str) -> bool:
    return method == "POST" and path.startswith(HEAVY_PREFIXES)
