"""Crash reports from the browser.

A page that throws cannot write to the server log. The web app posts the
message, the page and the last API request id it saw, so the report lands in
the same log stream as the request that caused it. Every field is folded onto
one line first, because the text comes from the browser.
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


def _one_line(value: str | None, limit: int) -> str:
    """Collapse whitespace so a report cannot forge extra log lines."""
    if not value:
        return ""
    return " ".join(value.split())[:limit]


def _stack_on_one_line(value: str | None) -> str:
    """Keep the stack readable, but never let it add a log line."""
    if not value:
        return ""
    return " | ".join(line.strip() for line in value.splitlines() if line.strip())[:8000]


@router.post("", status_code=202)
async def report_client_error(report: ClientErrorReport, request: Request) -> dict:
    """Log one browser crash on a single line. Never fails the caller."""
    request_id = getattr(request.state, "request_id", None)
    logger.error(
        "Client crash page=%s api_request_id=%s client_request_id=%s message=%s "
        "user_agent=%s stack=%s",
        _one_line(report.page, 500) or "unknown",
        _one_line(request_id, 64) or "unknown",
        _one_line(report.request_id, 64) or "none",
        _one_line(report.message, 2000),
        _one_line(report.user_agent, 200) or "unknown",
        _stack_on_one_line(report.stack) or "(no stack)",
    )
    return {"received": True, "request_id": request_id}
