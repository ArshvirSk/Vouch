import os
import time
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.middleware.rate_limit import RateLimitMiddleware

# CI sets this and provides a Redis service. Locally the shared-counter test
# skips when no Redis answers.
TEST_REDIS_URL = os.environ.get("VOUCH_TEST_REDIS_URL", "redis://localhost:6379/0")


def make_client(default_limit: int = 2, auth_limit: int = 1, redis_client=None) -> TestClient:
    app = FastAPI()
    app.add_middleware(
        RateLimitMiddleware,
        default_per_minute=default_limit,
        auth_per_minute=auth_limit,
        redis_client=redis_client,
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


class FakeRedis:
    """Async stand-in that fails until `fail` is cleared."""

    def __init__(self) -> None:
        self.fail = True
        self.calls = 0
        self.counts: dict[str, int] = {}

    async def incr(self, key: str) -> int:
        self.calls += 1
        if self.fail:
            raise ConnectionError("redis is down")
        self.counts[key] = self.counts.get(key, 0) + 1
        return self.counts[key]

    async def expire(self, key: str, seconds: int) -> bool:
        return True

    async def ttl(self, key: str) -> int:
        return 60


def test_redis_is_retried_after_the_cooldown(monkeypatch):
    """A Redis blip must not leave the process on memory limits for good."""
    from app.middleware import rate_limit

    fake = FakeRedis()
    clock = [1000.0]
    # Replace the module's clock so the cooldown can be crossed without a wait.
    monkeypatch.setattr(
        rate_limit,
        "time",
        SimpleNamespace(monotonic=lambda: clock[0], time=time.time),
    )
    client = make_client(default_limit=5, redis_client=fake)

    assert client.get("/things").status_code == 200
    assert fake.calls == 1  # tried Redis, failed, counted in memory

    assert client.get("/things").status_code == 200
    assert fake.calls == 1  # still inside the cooldown

    fake.fail = False
    clock[0] += rate_limit.REDIS_RETRY_SECONDS + 1
    assert client.get("/things").status_code == 200
    assert fake.calls == 2  # Redis is used again


def _redis_answers(url: str) -> bool:
    try:
        import redis

        redis.Redis.from_url(url, socket_connect_timeout=1).ping()
        return True
    except Exception:  # noqa: BLE001 - any failure means "no Redis here"
        return False


@pytest.fixture
def shared_redis(monkeypatch):
    """Point the middleware at a real Redis and clear its counters first."""
    if not _redis_answers(TEST_REDIS_URL):
        if os.environ.get("VOUCH_TEST_REDIS_URL"):
            pytest.fail(f"VOUCH_TEST_REDIS_URL is set but Redis did not answer: {TEST_REDIS_URL}")
        pytest.skip(f"no Redis server at {TEST_REDIS_URL}")

    import redis

    admin = redis.Redis.from_url(TEST_REDIS_URL)
    for key in admin.scan_iter("vouch:rate:*"):
        admin.delete(key)

    settings = SimpleNamespace(
        rate_limit_use_redis=True,
        redis_url=TEST_REDIS_URL,
        rate_limit_per_minute=120,
        auth_rate_limit_per_minute=10,
        trusted_proxy_count=0,
    )
    monkeypatch.setattr("app.middleware.rate_limit.get_settings", lambda: settings)
    yield settings
    for key in admin.scan_iter("vouch:rate:*"):
        admin.delete(key)


def test_counters_are_shared_across_processes(shared_redis):
    """Two middleware instances, each with its own memory, share one budget.

    Against in-memory counters the first app would allow three of its own
    requests. It must stop at two, because the other app spent one of the
    three the shared window allows.
    """
    # A `with` block keeps one event loop per client. Without it each request
    # runs on a fresh loop and the async Redis client loses its connection.
    with make_client(default_limit=3) as first, make_client(default_limit=3) as second:
        # Stay inside one fixed one-minute window so no reset can hide a bug.
        remaining = 60 - (time.time() % 60)
        if remaining < 4:
            time.sleep(remaining + 0.2)

        assert first.get("/things").status_code == 200
        assert first.get("/things").status_code == 200
        assert second.get("/things").status_code == 200

        blocked = first.get("/things")
        assert blocked.status_code == 429
        assert blocked.headers["x-ratelimit-limit"] == "3"
        assert blocked.headers["retry-after"]
        # The other process sees the same full budget.
        assert second.get("/things").status_code == 429
