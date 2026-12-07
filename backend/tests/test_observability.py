from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.middleware.observability import (
    RequestContextMiddleware,
    SecurityHeadersMiddleware,
)


def make_client() -> TestClient:
    app = FastAPI()
    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(SecurityHeadersMiddleware)

    @app.get("/thing")
    def thing():
        return {"ok": True}

    return TestClient(app)


def test_request_id_is_generated_and_echoed():
    client = make_client()
    first = client.get("/thing")
    second = client.get("/thing")
    assert first.headers["x-request-id"]
    assert first.headers["x-request-id"] != second.headers["x-request-id"]


def test_incoming_request_id_is_preserved():
    client = make_client()
    response = client.get("/thing", headers={"X-Request-ID": "trace-123"})
    assert response.headers["x-request-id"] == "trace-123"


def test_security_headers_are_present():
    client = make_client()
    response = client.get("/thing")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
