"""Crash reports from the browser.

A page that throws cannot write to the server log. The web app posts the
message, the page and the last API request id it saw, so the report lands in
the same log stream as the request that caused it.
"""

import logging

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/client-errors", tags=["client-errors"])


class ClientErrorReport(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    stack: str | None = Field(default=None, max_length=8000)
    page: str | None = Field(default=None, max_length=500)
    request_id: str | None = Field(default=None, max_length=64)
    user_agent: str | None = Field(default=None, max_length=500)


@router.post("", status_code=202)
async def report_client_error(report: ClientErrorReport, request: Request) -> dict:
    """Log one browser crash. Never fails the caller."""
    request_id = getattr(request.state, "request_id", None)
    logger.error(
        "Client crash page=%s api_request_id=%s client_request_id=%s message=%s\n%s",
        report.page or "unknown",
        request_id or "unknown",
        report.request_id or "none",
        report.message,
        report.stack or "(no stack)",
    )
    return {"received": True, "request_id": request_id}
