"""Quorum recovery after a seat is voided (SQLite)."""

from __future__ import annotations

import os
import sys
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.database import Base
from sqlalchemy.dialects.postgresql import JSONB

JSONB.cache_ok = True


@pytest.fixture(scope="session", autouse=True)
def _sqlite_compat():
    from sqlalchemy import JSON, DefaultClause, text as sa_text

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


from app.models.bridging import BridgingResult
from app.models.commitment import (
    Commitment,
    CommitmentJuror,
    CommitmentStatus,
    JuryPool,
)
from app.models.notification import Notification, NotificationType
from app.models.user import User
from app.services.quorum import EXTENSION_HOURS, ensure_quorum, quorum_target


@pytest_asyncio.fixture
async def db():
    engine = create_async_engine("sqlite+aiosqlite://")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    async with maker() as session:
        yield session
    await engine.dispose()


def _user(ward: str | None = None) -> User:
    return User(
        handle=f"u{uuid.uuid4().hex[:8]}",
        email=f"u{uuid.uuid4().hex[:6]}@t.dev",
        ward=ward,
        reputation_score=50,
        created_at=datetime.now(timezone.utc).replace(tzinfo=None)
        - timedelta(days=30),
    )


async def _seed_commitment(db, *, public: bool = True, target: int = 3):
    author = _user()
    db.add(author)
    await db.flush()
    commitment = Commitment(
        author_id=author.id,
        title="Quorum target",
        measurable_condition="The jury keeps enough seats to vote",
        deadline=datetime.now(timezone.utc) + timedelta(days=10),
        content_hash=f"hash-{uuid.uuid4()}",
        status=CommitmentStatus.IN_VERIFICATION,
        category="civic",
        is_public=public,
        jury_pool_size=target,
        ward="Ward 1",
    )
    db.add(commitment)
    await db.flush()
    for _ in range(target - 1):
        juror = _user(ward="Ward 1")
        db.add(juror)
        await db.flush()
        db.add(CommitmentJuror(
            commitment_id=commitment.id,
            juror_id=juror.id,
            invite_status="accepted",
        ))
    await db.commit()
    return author, commitment


@pytest.mark.asyncio
async def test_quorum_target_uses_pool_size_with_a_floor_of_three(db):
    _, commitment = await _seed_commitment(db, target=5)
    assert quorum_target(commitment) == 5

    commitment.jury_pool_size = None
    assert quorum_target(commitment) == 3


@pytest.mark.asyncio
async def test_short_quorum_refills_from_the_pool_and_notifies(db):
    _, commitment = await _seed_commitment(db)
    candidate = _user(ward="Ward 1")
    db.add(candidate)
    await db.flush()
    db.add(JuryPool(commitment_id=commitment.id, user_id=candidate.id))
    await db.commit()

    result = await ensure_quorum(db, commitment)
    await db.commit()

    assert result["action"] == "refilled"
    assert result["added"] == 1
    seat = await db.execute(
        select(CommitmentJuror).where(
            CommitmentJuror.commitment_id == commitment.id,
            CommitmentJuror.juror_id == candidate.id,
        )
    )
    assert seat.scalar_one().invite_status == "pending"
    note = await db.execute(
        select(Notification).where(
            Notification.user_id == candidate.id,
            Notification.type == NotificationType.INVITE,
        )
    )
    assert note.scalars().all()


@pytest.mark.asyncio
async def test_empty_pool_extends_the_voting_window_once(db):
    _, commitment = await _seed_commitment(db)

    result = await ensure_quorum(db, commitment)
    await db.commit()

    assert result["action"] == "extended"
    refreshed = await db.get(Commitment, commitment.id)
    assert refreshed.vote_window_extended is True
    assert refreshed.voting_ends_at is not None
    expected = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(
        hours=EXTENSION_HOURS
    )
    assert abs((refreshed.voting_ends_at - expected).total_seconds()) < 60
    assert refreshed.status == CommitmentStatus.IN_VERIFICATION


@pytest.mark.asyncio
async def test_still_short_after_the_extension_resolves_as_disputed(db):
    _, commitment = await _seed_commitment(db)
    commitment.vote_window_extended = True
    await db.commit()

    result = await ensure_quorum(db, commitment)
    await db.commit()

    assert result["action"] == "disputed"
    assert result["reason"] == "quorum_lost"
    refreshed = await db.get(Commitment, commitment.id)
    assert refreshed.status == CommitmentStatus.DISPUTED
    assert refreshed.resolved_at is not None
    stored = await db.execute(
        select(BridgingResult).where(BridgingResult.commitment_id == commitment.id)
    )
    row = stored.scalar_one()
    assert row.verdict == "disputed"
    assert row.reason == "quorum_lost"
