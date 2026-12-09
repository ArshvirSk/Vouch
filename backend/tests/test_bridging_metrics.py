"""Pilot bridging metrics endpoint (SQLite)."""

from __future__ import annotations

import os
import sys
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio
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
from app.models.commitment import Commitment, CommitmentStatus
from app.models.user import User
from app.models.vote import Vote, VoteChoice
from app.routers.bridging_metrics import bridging_metrics


@pytest_asyncio.fixture
async def db():
    engine = create_async_engine("sqlite+aiosqlite://")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    async with maker() as session:
        yield session
    await engine.dispose()


async def _seed(db):
    mod = User(
        handle=f"mod{uuid.uuid4().hex[:8]}",
        email=f"mod{uuid.uuid4().hex[:6]}@t.dev",
        is_moderator=True,
        ward="Ward 1",
        reputation_score=50,
        created_at=datetime.now(timezone.utc).replace(tzinfo=None)
        - timedelta(days=30),
    )
    juror = User(
        handle=f"j{uuid.uuid4().hex[:8]}",
        email=f"j{uuid.uuid4().hex[:6]}@t.dev",
        ward="Ward 2",
        reputation_score=50,
        created_at=datetime.now(timezone.utc).replace(tzinfo=None)
        - timedelta(days=30),
    )
    ineligible = User(
        handle=f"n{uuid.uuid4().hex[:8]}",
        email=f"n{uuid.uuid4().hex[:6]}@t.dev",
        ward="Ward 2",
        reputation_score=50,
        created_at=datetime.now(timezone.utc).replace(tzinfo=None)
        - timedelta(days=2),
    )
    db.add_all([mod, juror, ineligible])
    await db.flush()

    civic = Commitment(
        author_id=mod.id,
        title="Civic promise",
        measurable_condition="The promise was verified",
        deadline=datetime.now(timezone.utc) + timedelta(days=10),
        content_hash=f"hash-{uuid.uuid4()}",
        status=CommitmentStatus.MET,
        category="civic",
        is_public=True,
        jury_pool_size=5,
        ward="Ward 2",
    )
    personal = Commitment(
        author_id=mod.id,
        title="Personal promise",
        measurable_condition="The author delivered",
        deadline=datetime.now(timezone.utc) + timedelta(days=10),
        content_hash=f"hash-{uuid.uuid4()}",
        status=CommitmentStatus.MET,
        category="personal",
    )
    db.add_all([civic, personal])
    await db.flush()

    # Five resolved civic ballots make the juror eligible for clustering.
    for index in range(5):
        commitment = Commitment(
            author_id=mod.id,
            title=f"History {index}",
            measurable_condition="The promise was verified",
            deadline=datetime.now(timezone.utc) + timedelta(days=10),
            content_hash=f"hash-{uuid.uuid4()}",
            status=CommitmentStatus.MET,
            category="civic",
            is_public=True,
            jury_pool_size=5,
            ward="Ward 2",
        )
        db.add(commitment)
        await db.flush()
        db.add(Vote(
            commitment_id=commitment.id,
            juror_id=juror.id,
            vote=VoteChoice.MET,
        ))

    db.add(Vote(
        commitment_id=civic.id,
        juror_id=juror.id,
        vote=VoteChoice.MET,
    ))
    db.add(Vote(
        commitment_id=personal.id,
        juror_id=juror.id,
        vote=VoteChoice.BROKEN,
    ))
    db.add(BridgingResult(
        commitment_id=civic.id,
        verdict="met",
        applied=True,
        cluster_count=2,
        winning_clusters=2,
        clusters=[],
    ))
    await db.commit()
    return mod


@pytest.mark.asyncio
async def test_bridging_metrics_reports_pilot_numbers(db):
    mod = await _seed(db)

    metrics = await bridging_metrics(db=db, current_user=mod)

    assert metrics["civic_verdicts"] == 1
    assert metrics["bridging_applied"] == 1
    assert metrics["bridging_applied_pct"] == 100.0
    # Six civic ballots from one juror (the personal ballot is excluded).
    assert metrics["average_ballots_per_juror"] == 6.0
    # Only the aged juror with five resolved civic ballots qualifies. The
    # moderator has no civic ballots and the fresh account is too young.
    assert metrics["eligible_jurors_by_ward"] == [
        {"ward": "Ward 2", "eligible_jurors": 1}
    ]
