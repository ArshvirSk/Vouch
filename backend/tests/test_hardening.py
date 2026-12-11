"""Tests for the operational hardening pass.

Covers the single-run job lock, Redis rate-limit counters, error reporting,
and the commitment edit/delete routes.
"""

import logging
import os
import sys
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
import pytest_asyncio
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.database import Base
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy import JSON, DefaultClause, text as sa_text


@pytest.fixture(scope="session", autouse=True)
def _sqlite_compat():
    JSONB.cache_ok = True
    for table in Base.metadata.tables.values():
        for col in table.columns:
            if isinstance(col.type, JSONB):
                col.type = JSON()
            if col.server_default is not None:
                default_sql = str(col.server_default.arg)
                if "gen_random_uuid" in default_sql:
                    col.server_default = None
                elif default_sql == "now()":
                    col.server_default = DefaultClause(sa_text("CURRENT_TIMESTAMP"))
    yield


from app.config import Settings
from app.middleware.rate_limit import RateLimitMiddleware
from app.models.commitment import (
    Commitment,
    CommitmentJuror,
    CommitmentStatus,
    JuryPool,
)
from app.models.user import User
from app.routers import commitments as commitments_router
from app.schemas import CommitmentUpdate
from app.services import error_reporting
from app.tasks import run_lock


@pytest_asyncio.fixture
async def db():
    engine = create_async_engine("sqlite+aiosqlite://")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    async with maker() as session:
        yield session
    await engine.dispose()


@pytest_asyncio.fixture
async def seeded(db):
    author = User(handle=f"a{uuid.uuid4().hex[:8]}", email=f"a{uuid.uuid4().hex[:6]}@t.dev")
    other = User(handle=f"o{uuid.uuid4().hex[:8]}", email=f"o{uuid.uuid4().hex[:6]}@t.dev")
    juror = User(handle=f"j{uuid.uuid4().hex[:8]}", email=f"j{uuid.uuid4().hex[:6]}@t.dev")
    db.add_all([author, other, juror])
    await db.flush()

    commitment = Commitment(
        author_id=author.id,
        title="Fix the ward park",
        description="Broken swings",
        measurable_condition="All 6 swings usable, checked by a juror visit",
        deadline=datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=30),
        content_hash="0" * 64,
        category="personal",
    )
    db.add(commitment)
    await db.flush()
    db.add(CommitmentJuror(commitment_id=commitment.id, juror_id=juror.id))
    db.add(JuryPool(commitment_id=commitment.id, user_id=juror.id))
    await db.commit()
    return {"author": author, "other": other, "juror": juror, "commitment": commitment}


# ── Job lock ────────────────────────────────────────────────────────────────


def test_lock_keys_are_stable_and_distinct():
    assert run_lock.lock_key("anchor_batch") == run_lock.lock_key("anchor_batch")
    assert run_lock.lock_key("anchor_batch") != run_lock.lock_key("jury_selection")
    assert -(2**63) <= run_lock.lock_key("x") < 2**63


@pytest.mark.asyncio
async def test_non_postgres_engine_runs_job(monkeypatch):
    monkeypatch.setattr(run_lock, "engine", SimpleNamespace(dialect=SimpleNamespace(name="sqlite")))
    calls = []

    async def job():
        calls.append(1)
        return {"ran": True}

    assert await run_lock.run_exclusive("job", job) == {"ran": True}
    assert calls == [1]


@pytest.mark.asyncio
async def test_postgres_lock_held_elsewhere_skips_job(monkeypatch):
    class FakeResult:
        def __init__(self, value):
            self.value = value

        def scalar(self):
            return self.value

    class FakeConn:
        async def execute(self, statement, params=None):
            return FakeResult(False)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

    fake_engine = SimpleNamespace(
        dialect=SimpleNamespace(name="postgresql"), connect=lambda: FakeConn()
    )
    monkeypatch.setattr(run_lock, "engine", fake_engine)
    calls = []

    async def job():
        calls.append(1)

    assert await run_lock.run_exclusive("job", job) is None
    assert calls == []


# ── Redis rate limiting ────────────────────────────────────────────────────


class FakeRedis:
    def __init__(self):
        self.counts: dict[str, int] = {}

    async def incr(self, key):
        self.counts[key] = self.counts.get(key, 0) + 1
        return self.counts[key]

    async def expire(self, key, ttl):
        return True

    async def ttl(self, key):
        return 60


class BrokenRedis(FakeRedis):
    async def incr(self, key):
        raise ConnectionError("redis is down")


def _client(redis_client, limit=2):
    app = FastAPI()
    app.add_middleware(
        RateLimitMiddleware,
        default_per_minute=limit,
        auth_per_minute=1,
        redis_client=redis_client,
    )

    @app.get("/things")
    def things():
        return {"ok": True}

    @app.get("/health")
    def health():
        return {"ok": True}

    return TestClient(app)


def test_redis_counters_block_after_limit():
    redis = FakeRedis()
    client = _client(redis, limit=2)
    assert client.get("/things").status_code == 200
    assert client.get("/things").status_code == 200
    blocked = client.get("/things")
    assert blocked.status_code == 429
    assert blocked.headers["retry-after"]
    # One counter for this client IP in the default bucket; the third request
    # increments it even though it is rejected.
    assert list(redis.counts.values()) == [3]
    assert "default" in next(iter(redis.counts))


def test_redis_failure_falls_back_to_memory():
    client = _client(BrokenRedis(), limit=1)
    assert client.get("/things").status_code == 200
    assert client.get("/things").status_code == 429


# ── Error reporting ────────────────────────────────────────────────────────


def test_no_dsn_keeps_sentry_off():
    assert error_reporting.init_error_reporting(Settings(sentry_dsn=None)) is False
    assert error_reporting.sentry_enabled() is False


def test_unhandled_error_is_logged_with_request_id(caplog):
    with caplog.at_level(logging.ERROR):
        error_reporting.report_unhandled(
            RuntimeError("boom"), request_id="req-7", method="POST", path="/commitments"
        )
    text = "\n".join(record.message for record in caplog.records)
    assert "Unhandled error on POST /commitments" in text
    assert "req-7" in text
    assert any(record.exc_info for record in caplog.records)


# ── Edit and delete ────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_author_can_edit_open_commitment_and_hash_changes(db, seeded):
    d = seeded
    before = d["commitment"].content_hash

    response = await commitments_router.update_commitment(
        d["commitment"].id,
        CommitmentUpdate(title="Fix the ward park this month"),
        db=db,
        current_user=d["author"],
    )

    assert response.title == "Fix the ward park this month"
    assert response.content_hash != before
    assert d["commitment"].content_hash == response.content_hash


@pytest.mark.asyncio
async def test_non_author_cannot_edit(db, seeded):
    d = seeded
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as exc:
        await commitments_router.update_commitment(
            d["commitment"].id,
            CommitmentUpdate(title="Hijacked"),
            db=db,
            current_user=d["other"],
        )
    assert exc.value.status_code == 403


@pytest.mark.asyncio
async def test_edit_blocked_after_evidence_window(db, seeded):
    d = seeded
    from fastapi import HTTPException

    d["commitment"].status = CommitmentStatus.EVIDENCE_SUBMITTED
    await db.commit()

    with pytest.raises(HTTPException) as exc:
        await commitments_router.update_commitment(
            d["commitment"].id,
            CommitmentUpdate(title="Too late"),
            db=db,
            current_user=d["author"],
        )
    assert exc.value.status_code == 409


def test_update_schema_needs_a_field():
    with pytest.raises(ValidationError):
        CommitmentUpdate()


@pytest.mark.asyncio
async def test_author_can_delete_open_commitment_with_seats(db, seeded):
    d = seeded
    commitment_id = d["commitment"].id

    result = await commitments_router.delete_commitment(
        commitment_id, db=db, current_user=d["author"]
    )
    assert result["deleted"] is True

    assert await db.get(Commitment, commitment_id) is None
    seats = (await db.execute(
        select(CommitmentJuror).where(CommitmentJuror.commitment_id == commitment_id)
    )).scalars().all()
    assert seats == []


@pytest.mark.asyncio
async def test_non_author_cannot_delete(db, seeded):
    d = seeded
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as exc:
        await commitments_router.delete_commitment(
            d["commitment"].id, db=db, current_user=d["other"]
        )
    assert exc.value.status_code == 403
