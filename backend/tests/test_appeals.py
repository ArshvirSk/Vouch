"""Appeals after a quorum collapse seat a fresh jury (SQLite)."""

from __future__ import annotations

import os
import sys
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio
from fastapi import HTTPException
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
from app.models.user import User
from app.models.vote import Vote, VoteChoice
from app.routers.commitments import AppealRequest, appeal_commitment


@pytest_asyncio.fixture
async def db():
    engine = create_async_engine("sqlite+aiosqlite://")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    async with maker() as session:
        yield session
    await engine.dispose()


def _user(ward: str | None = "Ward 1") -> User:
    return User(
        handle=f"u{uuid.uuid4().hex[:8]}",
        email=f"u{uuid.uuid4().hex[:6]}@t.dev",
        ward=ward,
        reputation_score=40,
        created_at=datetime.now(timezone.utc).replace(tzinfo=None)
        - timedelta(days=30),
    )


async def _seed(db, *, pool_members: int):
    author = _user()
    db.add(author)
    await db.flush()
    commitment = Commitment(
        author_id=author.id,
        title="Drain never cleared",
        measurable_condition="Drain cleared and photographed",
        deadline=datetime.now(timezone.utc) + timedelta(days=10),
        content_hash=f"hash-{uuid.uuid4()}",
        status=CommitmentStatus.DISPUTED,
        category="civic",
        is_public=True,
        jury_pool_size=3,
        ward="Ward 1",
        resolved_at=datetime.now(timezone.utc).replace(tzinfo=None),
    )
    db.add(commitment)
    await db.flush()

    # The lost seats stay revoked, and one old ballot stays for the audit log.
    lost = _user()
    db.add(lost)
    await db.flush()
    db.add(CommitmentJuror(
        commitment_id=commitment.id,
        juror_id=lost.id,
        invite_status="revoked",
    ))
    db.add(Vote(
        commitment_id=commitment.id,
        juror_id=lost.id,
        vote=VoteChoice.MET,
    ))
    db.add(BridgingResult(
        commitment_id=commitment.id,
        verdict="disputed",
        applied=False,
        cluster_count=0,
        winning_clusters=0,
        reason="quorum_lost",
        clusters=[],
    ))
    for _ in range(pool_members):
        member = _user()
        db.add(member)
        await db.flush()
        db.add(JuryPool(commitment_id=commitment.id, user_id=member.id))
    await db.commit()
    return author, commitment, lost


@pytest.mark.asyncio
async def test_appeal_after_quorum_lost_draws_a_fresh_jury(db):
    author, commitment, lost = await _seed(db, pool_members=3)

    response = await appeal_commitment(
        commitment.id,
        AppealRequest(reason="Please hear this again with new residents"),
        db=db,
        current_user=author,
    )

    assert response.status == "in_verification"
    refreshed = await db.get(Commitment, commitment.id)
    assert refreshed.status == CommitmentStatus.IN_VERIFICATION
    assert refreshed.appeal_count == 1

    seats = (await db.execute(
        select(CommitmentJuror).where(
            CommitmentJuror.commitment_id == commitment.id
        )
    )).scalars().all()
    fresh = [seat for seat in seats if seat.invite_status == "pending"]
    assert len(fresh) == 3
    assert lost.id not in {seat.juror_id for seat in fresh}

    old_vote = (await db.execute(
        select(Vote).where(
            Vote.commitment_id == commitment.id,
            Vote.juror_id == lost.id,
        )
    )).scalar_one()
    assert old_vote.voided_at is not None
    assert old_vote.void_reason == "appeal_after_quorum_lost"


@pytest.mark.asyncio
async def test_appeal_after_quorum_lost_rejects_a_small_pool(db):
    author, commitment, _lost = await _seed(db, pool_members=2)

    with pytest.raises(HTTPException) as exc:
        await appeal_commitment(
            commitment.id,
            AppealRequest(reason="Please hear this again with new residents"),
            db=db,
            current_user=author,
        )

    assert exc.value.status_code == 409
    assert "pool is too small" in exc.value.detail
    refreshed = await db.get(Commitment, commitment.id)
    assert refreshed.status == CommitmentStatus.DISPUTED
    assert refreshed.appeal_count == 0
    seats = (await db.execute(
        select(CommitmentJuror).where(
            CommitmentJuror.commitment_id == commitment.id
        )
    )).scalars().all()
    assert all(seat.invite_status == "revoked" for seat in seats)
