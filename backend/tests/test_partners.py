"""Partner roster tests (SQLite)."""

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


from app.models.commitment import Commitment, CommitmentJuror, CommitmentStatus
from app.models.user import User
from app.routers.users import get_user_partners


@pytest_asyncio.fixture
async def db():
    engine = create_async_engine("sqlite+aiosqlite://")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    async with maker() as session:
        yield session
    await engine.dispose()


@pytest.mark.asyncio
async def test_partner_roster_counts_shared_kept_and_broken(db):
    owner = User(handle="owner", email="owner@t.dev")
    juror_a = User(handle="juror_a", email="a@t.dev")
    juror_b = User(handle="juror_b", email="b@t.dev")
    db.add_all([owner, juror_a, juror_b])
    await db.flush()

    commitments = [
        Commitment(
            author_id=owner.id,
            title="Kept promise",
            measurable_condition="Done by the deadline",
            deadline=datetime.now(timezone.utc) + timedelta(days=1),
            content_hash="h1",
            status=CommitmentStatus.MET,
        ),
        Commitment(
            author_id=owner.id,
            title="Broken promise",
            measurable_condition="Done by the deadline",
            deadline=datetime.now(timezone.utc) + timedelta(days=1),
            content_hash="h2",
            status=CommitmentStatus.BROKEN,
        ),
    ]
    db.add_all(commitments)
    await db.flush()

    db.add_all([
        CommitmentJuror(commitment_id=commitments[0].id, juror_id=juror_a.id, invite_status="accepted"),
        CommitmentJuror(commitment_id=commitments[1].id, juror_id=juror_a.id, invite_status="accepted"),
        CommitmentJuror(commitment_id=commitments[0].id, juror_id=juror_b.id, invite_status="accepted"),
    ])
    await db.commit()

    rows = await get_user_partners("owner", limit=50, db=db)
    by_handle = {row["handle"]: row for row in rows}

    assert by_handle["juror_a"]["shared_commitments"] == 2
    assert by_handle["juror_a"]["kept_count"] == 1
    assert by_handle["juror_a"]["broken_count"] == 1
    assert by_handle["juror_b"]["shared_commitments"] == 1
    assert by_handle["juror_b"]["kept_count"] == 1
