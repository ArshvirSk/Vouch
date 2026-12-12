"""Per-IP rate limiting.

Counters are kept in memory by default (one process). Set
VOUCH_RATE_LIMIT_USE_REDIS=true to share the counters through Redis, which a
multi-instance deployment needs so each instance enforces the same limit. If
Redis cannot serve a request, the middleware falls back to the in-memory window
for REDIS_RETRY_SECONDS, then tries Redis again, so a Redis outage cannot take
the API down and a short blip cannot leave the process on weaker limits.
"""

import logging
import time
from collections import defaultdict, deque

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from app.config import get_settings

logger = logging.getLogger(__name__)

WINDOW_SECONDS = 60
# After a Redis failure, wait this long before trying Redis again. Until then
# the process counts in memory, so a short outage cannot drop the limit for
# the rest of the process lifetime.
REDIS_RETRY_SECONDS = 30


def client_ip(request: Request, trusted_proxy_count: int) -> str:
    """Return the caller's address, trusting only configured proxies.

    A proxy appends the address it saw to X-Forwarded-For. With one trusted
    proxy the last entry is the real client; with two, the second-to-last is.
    Header values are ignored when no proxy is configured, so a client cannot
    pick its own rate-limit bucket.
    """
    host = request.client.host if request.client else "unknown"
    if trusted_proxy_count <= 0:
        return host
    forwarded = request.headers.get("x-forwarded-for", "")
    parts = [part.strip() for part in forwarded.split(",") if part.strip()]
    if len(parts) >= trusted_proxy_count:
        return parts[-trusted_proxy_count]
    return host


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(
        self,
        app,
        default_per_minute: int | None = None,
        auth_per_minute: int | None = None,
        redis_client=None,
    ):
        super().__init__(app)
        settings = get_settings()
        self.default_limit = default_per_minute or settings.rate_limit_per_minute
        self.auth_limit = auth_per_minute or settings.auth_rate_limit_per_minute
        self.trusted_proxy_count = settings.trusted_proxy_count
        self._hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)

        self._use_redis = settings.rate_limit_use_redis or redis_client is not None
        self._redis_url = settings.redis_url
        self._redis = redis_client
        self._redis_retry_at = 0.0

    def _limit_for(self, path: str) -> tuple[str, int]:
        if path.startswith("/auth") or path.startswith("/reports"):
            return "sensitive", self.auth_limit
        return "default", self.default_limit

    def _redis_client(self):
        if self._redis is None:
            import redis.asyncio as redis_asyncio

            self._redis = redis_asyncio.from_url(
                self._redis_url, decode_responses=True
            )
        return self._redis

    async def _redis_hit(
        self, client: str, bucket: str, limit: int
    ) -> tuple[bool, int]:
        """Count one request in a fixed one-minute window.

        Returns (allowed, retry_after_seconds).
        """
        window = int(time.time()) // WINDOW_SECONDS
        key = f"vouch:rate:{bucket}:{client}:{window}"
        redis = self._redis_client()
        count = await redis.incr(key)
        if count == 1:
            await redis.expire(key, WINDOW_SECONDS)
        ttl = await redis.ttl(key)
        retry_after = max(1, int(ttl) if ttl is not None and ttl > 0 else WINDOW_SECONDS)
        return count <= limit, retry_after

    def _memory_hit(self, client: str, bucket: str, limit: int) -> tuple[bool, int]:
        now = time.monotonic()
        window = self._hits[(client, bucket)]

        while window and now - window[0] >= WINDOW_SECONDS:
            window.popleft()

        if len(window) >= limit:
            return False, max(1, int(WINDOW_SECONDS - (now - window[0])))

        window.append(now)
        # Keep the map from growing without bound in a long-lived process.
        if len(self._hits) > 10_000:
            self._hits = defaultdict(
                deque,
                {k: v for k, v in self._hits.items() if v and now - v[-1] < WINDOW_SECONDS},
            )
        return True, 0

    async def dispatch(self, request: Request, call_next):
        if request.url.path in ("/health", "/ready"):
            return await call_next(request)

        bucket, limit = self._limit_for(request.url.path)
        client = client_ip(request, self.trusted_proxy_count)

        allowed, retry_after = True, 0
        retry_redis = self._use_redis and time.monotonic() >= self._redis_retry_at
        if retry_redis:
            try:
                allowed, retry_after = await self._redis_hit(client, bucket, limit)
            except Exception as exc:  # noqa: BLE001 - never fail a request on Redis
                self._redis_retry_at = time.monotonic() + REDIS_RETRY_SECONDS
                logger.warning(
                    "Redis rate limiting unavailable, using the in-memory window: %s",
                    exc,
                )
                allowed, retry_after = self._memory_hit(client, bucket, limit)
        else:
            allowed, retry_after = self._memory_hit(client, bucket, limit)

        if not allowed:
            return JSONResponse(
                status_code=429,
                content={"detail": "Too many requests. Try again shortly."},
                headers={
                    "Retry-After": str(retry_after),
                    "X-RateLimit-Limit": str(limit),
                },
            )

        response = await call_next(request)
        response.headers["X-RateLimit-Limit"] = str(limit)
        return response
