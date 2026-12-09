"""Jury invite acceptance, decline, replacement and quorum tests (SQLite)."""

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


from app.models.commitment import (
    Commitment,
    CommitmentCategory,
    CommitmentJuror,
    CommitmentStatus,
    JuryPool,
)
from app.models.user import User
from app.routers import jury_invite
from app.routers.votes import cast_vote
from app.schemas import VoteCreate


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
    j1 = User(handle=f"j{uuid.uuid4().hex[:8]}", email=f"j{uuid.uuid4().hex[:6]}@t.dev")
    j2 = User(handle=f"k{uuid.uuid4().hex[:8]}", email=f"k{uuid.uuid4().hex[:6]}@t.dev")
    outsider = User(handle=f"o{uuid.uuid4().hex[:8]}", email=f"o{uuid.uuid4().hex[:6]}@t.dev")
    second_outsider = User(
        handle=f"p{uuid.uuid4().hex[:8]}", email=f"p{uuid.uuid4().hex[:6]}@t.dev"
    )
    db.add_all([author, j1, j2, outsider, second_outsider])
    await db.flush()

    commitment = Commitment(
        author_id=author.id,
        title="Ship the invite flow",
        measurable_condition="Ship the invite flow by the deadline, checked by jurors",
        deadline=datetime.now(timezone.utc) + timedelta(days=30),
        content_hash="hash",
        status=CommitmentStatus.IN_VERIFICATION,
    )
    db.add(commitment)
    await db.flush()
    db.add_all([
        CommitmentJuror(commitment_id=commitment.id, juror_id=j1.id),
        CommitmentJuror(commitment_id=commitment.id, juror_id=j2.id),
    ])
    await db.commit()
    return {
        "author": author,
        "j1": j1,
        "j2": j2,
        "outsider": outsider,
        "second_outsider": second_outsider,
        "commitment": commitment,
    }


@pytest.mark.asyncio
async def test_pending_juror_cannot_vote(db, seeded):
    d = seeded
    with pytest.raises(HTTPException) as exc:
        await cast_vote(
            d["commitment"].id,
            VoteCreate(vote="met"),
            db=db,
            current_user=d["j1"],
        )
    assert exc.value.status_code == 403
    assert "Accept" in exc.value.detail


@pytest.mark.asyncio
async def test_accept_then_vote_waits_for_other_accepted_juror(db, seeded):
    d = seeded
    await jury_invite.respond_to_invite(
        d["commitment"].id,
        jury_invite.InviteResponseRequest(decision="accepted"),
        db=db,
        current_user=d["j1"],
    )
    await jury_invite.respond_to_invite(
        d["commitment"].id,
        jury_invite.InviteResponseRequest(decision="accepted"),
        db=db,
        current_user=d["j2"],
    )
    await cast_vote(d["commitment"].id, VoteCreate(vote="met"), db=db, current_user=d["j1"])

    invite = await jury_invite.get_invite(d["commitment"].id, db=db, current_user=d["j1"])
    assert invite["invite_status"] == "accepted"
    assert invite["can_vote"] is True


@pytest.mark.asyncio
async def test_decline_allows_replacement_invite(db, seeded):
    d = seeded
    await jury_invite.respond_to_invite(
        d["commitment"].id,
        jury_invite.InviteResponseRequest(decision="declined"),
        db=db,
        current_user=d["j1"],
    )

    result = await jury_invite.invite_replacement(
        d["commitment"].id,
        jury_invite.ReplacementInviteRequest(handle=d["outsider"].handle),
        db=db,
        current_user=d["author"],
    )
    assert result["status"] == "invited"

    replacement = await jury_invite.get_invite(
        d["commitment"].id, db=db, current_user=d["outsider"]
    )
    assert replacement["invite_status"] == "pending"

    with pytest.raises(HTTPException) as exc:
        await jury_invite.invite_replacement(
            d["commitment"].id,
            jury_invite.ReplacementInviteRequest(handle=d["second_outsider"].handle),
            db=db,
            current_user=d["author"],
        )
    assert exc.value.status_code == 409
    assert "one replacement" in exc.value.detail


@pytest.mark.asyncio
async def test_civic_replacement_comes_from_the_system_pool(db, seeded):
    d = seeded
    civic = Commitment(
        author_id=d["author"].id,
        title="Fix the ward drain",
        measurable_condition="Drain cleared and verified with photos",
        deadline=datetime.now(timezone.utc) + timedelta(days=30),
        content_hash="civic-hash",
        status=CommitmentStatus.IN_VERIFICATION,
        category=CommitmentCategory.CIVIC,
        is_public=True,
        jury_pool_size=3,
        ward="Ward 5",
    )
    d["outsider"].ward = "Ward 5"
    db.add(civic)
    await db.flush()
    db.add_all([
        CommitmentJuror(commitment_id=civic.id, juror_id=d["j1"].id),
        CommitmentJuror(commitment_id=civic.id, juror_id=d["j2"].id),
        JuryPool(commitment_id=civic.id, user_id=d["outsider"].id),
    ])
    await db.commit()

    await jury_invite.respond_to_invite(
        civic.id,
        jury_invite.InviteResponseRequest(decision="declined"),
        db=db,
        current_user=d["j1"],
    )
    with pytest.raises(HTTPException) as exc:
        await jury_invite.invite_replacement(
            civic.id,
            jury_invite.ReplacementInviteRequest(handle=d["second_outsider"].handle),
            db=db,
            current_user=d["author"],
        )
    assert exc.value.status_code == 400
    assert "system jury pool" in exc.value.detail

    result = await jury_invite.invite_replacement(
        civic.id,
        jury_invite.ReplacementInviteRequest(),
        db=db,
        current_user=d["author"],
    )
    assert result["status"] == "invited"
    assert result["source"] == "pool"
    assert result["handle"] == d["outsider"].handle

    refreshed = await db.get(Commitment, civic.id)
    assert refreshed.replacement_count == 1


@pytest.mark.asyncio
async def test_declined_juror_is_not_counted_in_quorum(db, seeded):
    d = seeded
    await jury_invite.respond_to_invite(
        d["commitment"].id,
        jury_invite.InviteResponseRequest(decision="accepted"),
        db=db,
        current_user=d["j1"],
    )
    await jury_invite.respond_to_invite(
        d["commitment"].id,
        jury_invite.InviteResponseRequest(decision="declined"),
        db=db,
        current_user=d["j2"],
    )

    await cast_vote(d["commitment"].id, VoteCreate(vote="met"), db=db, current_user=d["j1"])

    refreshed = await db.get(Commitment, d["commitment"].id)
    assert refreshed.status == CommitmentStatus.MET


@pytest.mark.asyncio
async def test_author_cannot_replace_without_a_declined_seat(db, seeded):
    d = seeded
    with pytest.raises(HTTPException) as exc:
        await jury_invite.invite_replacement(
            d["commitment"].id,
            jury_invite.ReplacementInviteRequest(handle=d["outsider"].handle),
            db=db,
            current_user=d["author"],
        )
    assert exc.value.status_code == 409
