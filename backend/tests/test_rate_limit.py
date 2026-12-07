from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.middleware.rate_limit import RateLimitMiddleware


def make_client(default_limit: int = 2, auth_limit: int = 1) -> TestClient:
    app = FastAPI()
    app.add_middleware(
        RateLimitMiddleware,
        default_per_minute=default_limit,
        auth_per_minute=auth_limit,
    )

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/things")
    def things():
        return {"ok": True}

    @app.post("/auth/sync")
    def sync():
        return {"ok": True}

    return TestClient(app)


def test_default_bucket_blocks_after_limit():
    client = make_client(default_limit=2)
    assert client.get("/things").status_code == 200
    assert client.get("/things").status_code == 200
    blocked = client.get("/things")
    assert blocked.status_code == 429
    assert blocked.headers["retry-after"]
    assert blocked.headers["x-ratelimit-limit"] == "2"


def test_sensitive_bucket_has_its_own_limit():
    client = make_client(default_limit=10, auth_limit=1)
    assert client.post("/auth/sync").status_code == 200
    assert client.post("/auth/sync").status_code == 429
    # A different bucket is unaffected.
    assert client.get("/things").status_code == 200


def test_health_is_exempt():
    client = make_client(default_limit=1)
    for _ in range(5):
        assert client.get("/health").status_code == 200
