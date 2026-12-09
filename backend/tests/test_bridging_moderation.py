"""Moderator resolution for anti-sybil bridging flags (SQLite)."""

from __future__ import annotations

import os
import sys
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio
from fastapi import HTTPException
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


from app.auth import require_moderator
from app.models.bridging import BridgingResult
from app.models.commitment import Commitment, CommitmentStatus
from app.models.user import User
from app.routers.admin import BridgingFlagDecision, resolve_bridging_flag
from app.routers.jury_pool import join_jury_pool


@pytest_asyncio.fixture
async def db():
    engine = create_async_engine("sqlite+aiosqlite://")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    async with maker() as session:
        yield session
    await engine.dispose()


async def _seed(db, action="clear"):
    mod = User(
        handle=f"mod{uuid.uuid4().hex[:8]}",
        email=f"mod{uuid.uuid4().hex[:6]}@t.dev",
        is_moderator=True,
    )
    voters = [
        User(
            handle=f"v{uuid.uuid4().hex[:8]}",
            email=f"v{uuid.uuid4().hex[:6]}@t.dev",
            reputation_score=50,
            created_at=datetime.now(timezone.utc).replace(tzinfo=None)
            - timedelta(days=30),
        )
        for _ in range(4)
    ]
    db.add_all([mod, *voters])
    await db.flush()

    commitment = Commitment(
        author_id=mod.id,
        title="Bridge flag target",
        measurable_condition="The flagged verdict is reviewed by a moderator",
        deadline=datetime.now(timezone.utc) + timedelta(days=30),
        content_hash=f"hash-{uuid.uuid4()}",
        status=CommitmentStatus.MET,
        category="civic",
        is_public=True,
        jury_pool_size=5,
        ward="Ward 1",
    )
    db.add(commitment)
    await db.flush()

    result = BridgingResult(
        commitment_id=commitment.id,
        verdict="met",
        applied=True,
        cluster_count=2,
        winning_clusters=2,
        reason="flagged_cluster_overlap",
        bridging_flagged=True,
        clusters=[
            {
                "cluster_id": 0,
                "juror_ids": [str(voters[0].id), str(voters[1].id)],
                "size": 2,
                "met": 2,
                "broken": 0,
                "abstain": 0,
                "choice": "met",
            },
            {
                "cluster_id": 1,
                "juror_ids": [str(voters[2].id), str(voters[3].id)],
                "size": 2,
                "met": 2,
                "broken": 0,
                "abstain": 0,
                "choice": "met",
            },
        ],
    )
    db.add(result)
    await db.commit()
    return mod, voters, commitment, result


@pytest.mark.asyncio
async def test_clear_removes_flag_and_keeps_verdict(db):
    mod, voters, commitment, result = await _seed(db)
    response = await resolve_bridging_flag(
        result.id,
        BridgingFlagDecision(action="clear"),
        db=db,
        current_user=mod,
    )
    assert response["status"] == "cleared"
    refreshed = await db.get(BridgingResult, result.id)
    assert refreshed.bridging_flagged is False
    assert refreshed.reason is None
    assert refreshed.verdict == "met"
    target = await db.get(Commitment, commitment.id)
    assert target.status == CommitmentStatus.MET
    for voter in voters:
        await db.refresh(voter)
        assert voter.bridging_excluded is False
        assert voter.is_suspended is False


@pytest.mark.asyncio
async def test_confirm_sybil_disputes_and_excludes_accounts(db):
    mod, voters, commitment, result = await _seed(db)
    response = await resolve_bridging_flag(
        result.id,
        BridgingFlagDecision(action="confirm_sybil"),
        db=db,
        current_user=mod,
    )
    assert response["excluded_accounts"] == 4
    assert response["suspended_accounts"] == 0
    refreshed = await db.get(BridgingResult, result.id)
    assert refreshed.verdict == "disputed"
    assert refreshed.reason == "sybil_confirmed"
    assert refreshed.bridging_flagged is False
    target = await db.get(Commitment, commitment.id)
    assert target.status == CommitmentStatus.DISPUTED
    for voter in voters:
        await db.refresh(voter)
        assert voter.bridging_excluded is True
        assert voter.is_suspended is False


@pytest.mark.asyncio
async def test_suspend_accounts_also_blocks_jury_pools(db):
    mod, voters, _commitment, result = await _seed(db)
    response = await resolve_bridging_flag(
        result.id,
        BridgingFlagDecision(action="suspend_accounts"),
        db=db,
        current_user=mod,
    )
    assert response["suspended_accounts"] == 4
    for voter in voters:
        await db.refresh(voter)
        assert voter.bridging_excluded is True
        assert voter.is_suspended is True

    with pytest.raises(HTTPException) as exc:
        await join_jury_pool(
            _commitment.id,
            req=None,
            db=db,
            current_user=voters[0],
        )
    assert exc.value.status_code == 403


@pytest.mark.asyncio
async def test_non_moderator_is_forbidden(db):
    nonmod = User(
        handle=f"u{uuid.uuid4().hex[:8]}",
        email=f"u{uuid.uuid4().hex[:6]}@t.dev",
        is_moderator=False,
    )
    db.add(nonmod)
    await db.commit()
    with pytest.raises(HTTPException) as exc:
        await require_moderator(nonmod)
    assert exc.value.status_code == 403
