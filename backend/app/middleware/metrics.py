"""Count every response for the /metrics endpoint."""

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware

from app.services.metrics import record_request


class MetricsMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        # The scrape itself would add noise to the series it returns.
        if request.url.path != "/metrics":
            record_request(request.method, request.url.path, response.status_code)
        return response
