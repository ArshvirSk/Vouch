"""Best-effort per-IP rate limiting.

In-memory fixed windows, one process. That is enough to blunt accidental
loops and credential stuffing on a single API instance; a multi-instance
deployment should move the counters to Redis.
"""

import time
from collections import defaultdict, deque

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from app.config import get_settings


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(
        self,
        app,
        default_per_minute: int | None = None,
        auth_per_minute: int | None = None,
    ):
        super().__init__(app)
        settings = get_settings()
        self.default_limit = default_per_minute or settings.rate_limit_per_minute
        self.auth_limit = auth_per_minute or settings.auth_rate_limit_per_minute
        self._hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)

    def _limit_for(self, path: str) -> tuple[str, int]:
        if path.startswith("/auth") or path.startswith("/reports"):
            return "sensitive", self.auth_limit
        return "default", self.default_limit

    async def dispatch(self, request: Request, call_next):
        if request.url.path in ("/health", "/ready"):
            return await call_next(request)

        bucket, limit = self._limit_for(request.url.path)
        client = request.client.host if request.client else "unknown"
        key = (client, bucket)
        now = time.monotonic()
        window = self._hits[key]

        while window and now - window[0] >= 60:
            window.popleft()

        if len(window) >= limit:
            retry_after = max(1, int(60 - (now - window[0])))
            return JSONResponse(
                status_code=429,
                content={"detail": "Too many requests. Try again shortly."},
                headers={
                    "Retry-After": str(retry_after),
                    "X-RateLimit-Limit": str(limit),
                },
            )

        window.append(now)
        # Keep the map from growing without bound in a long-lived process.
        if len(self._hits) > 10_000:
            self._hits = defaultdict(
                deque,
                {k: v for k, v in self._hits.items() if v and now - v[-1] < 60},
            )

        response = await call_next(request)
        response.headers["X-RateLimit-Limit"] = str(limit)
        return response
