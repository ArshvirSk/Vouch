"""Tests for `POST /client-errors`, the browser crash report."""

import logging

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.middleware.observability import RequestContextMiddleware
from app.routers import client_errors

LOGGER = "app.routers.client_errors"

VALID_REPORT = {
    "message": "Invalid time value",
    "stack": "at VerdictOverTimeChart",
    "page": "/commitment/abc",
    "request_id": "req-1",
    "user_agent": "playwright",
}


def make_client() -> TestClient:
    app = FastAPI()
    app.add_middleware(RequestContextMiddleware)
    app.include_router(client_errors.router)
    return TestClient(app)


def test_a_report_is_accepted_and_logged(caplog):
    caplog.set_level(logging.ERROR, logger=LOGGER)
    response = make_client().post("/client-errors", json=VALID_REPORT)

    assert response.status_code == 202
    body = response.json()
    assert body["received"] is True
    assert body["request_id"]
    assert response.headers["x-request-id"] == body["request_id"]

    logged = "\n".join(record.getMessage() for record in caplog.records)
    assert "Client crash" in logged
    assert "/commitment/abc" in logged
    assert "Invalid time value" in logged
    assert "req-1" in logged


def test_an_empty_message_is_rejected():
    response = make_client().post("/client-errors", json={"message": ""})
    assert response.status_code == 422


def test_an_overlong_message_is_rejected():
    response = make_client().post("/client-errors", json={"message": "x" * 2001})
    assert response.status_code == 422


def test_newlines_cannot_forge_log_lines(caplog):
    caplog.set_level(logging.ERROR, logger=LOGGER)
    response = make_client().post(
        "/client-errors",
        json={
            "message": "first line\nsecond line",
            "page": "/x\nfake access line",
            "stack": "at a\nat b",
            "user_agent": "ua\nmore",
        },
    )

    assert response.status_code == 202
    records = [r.getMessage() for r in caplog.records if r.name == LOGGER]
    assert records
    for line in records:
        assert "\n" not in line
        assert "\r" not in line
    assert "first line second line" in records[0]
    assert "fake access line" in records[0]
