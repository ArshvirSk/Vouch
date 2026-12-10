"""Moderator resolution for anti-sybil bridging flags (SQLite)."""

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


from app.auth import _dev_user, require_moderator
from app.config import Settings
from app.models.bridging import BridgingResult
from app.models.commitment import (
    Commitment,
    CommitmentJuror,
    CommitmentStatus,
)
from app.models.reputation import ReputationEvent, ReputationReason
from app.models.user import User
from app.models.vote import Vote, VoteChoice
from app.routers import admin as admin_module
from app.routers.admin import BridgingFlagDecision, resolve_bridging_flag
from app.routers.jury_pool import join_jury_pool
from app.services.bridging import BridgingOutcome
from app.config import get_settings
from app.services.jury_resolution import resolve_commitment
from app.services.reputation_service import recompute_reputation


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


async def _open_commitment_with_vote(db, mod, voter):
    commitment = Commitment(
        author_id=mod.id,
        title="Still open",
        measurable_condition="The work is finished before the deadline",
        deadline=datetime.now(timezone.utc) + timedelta(days=10),
        content_hash=f"hash-{uuid.uuid4()}",
        status=CommitmentStatus.IN_VERIFICATION,
        category="civic",
        is_public=True,
        jury_pool_size=5,
        ward="Ward 1",
    )
    db.add(commitment)
    await db.flush()
    db.add(CommitmentJuror(
        commitment_id=commitment.id,
        juror_id=voter.id,
        invite_status="accepted",
    ))
    db.add(Vote(
        commitment_id=commitment.id,
        juror_id=voter.id,
        vote=VoteChoice.MET,
    ))
    await db.commit()
    return commitment


@pytest.mark.asyncio
async def test_confirm_sybil_voids_open_ballots_without_deleting(db):
    mod, voters, _commitment, result = await _seed(db)
    open_commitment = await _open_commitment_with_vote(db, mod, voters[0])

    response = await resolve_bridging_flag(
        result.id,
        BridgingFlagDecision(action="confirm_sybil"),
        db=db,
        current_user=mod,
    )

    assert response["voided_open_ballots"] == 1
    remaining = await db.execute(
        select(Vote).where(Vote.commitment_id == open_commitment.id)
    )
    row = remaining.scalar_one()
    assert row.voided_at is not None
    assert row.voided_by == mod.id
    assert row.void_reason == "sybil_confirmed"
    invite = await db.execute(
        select(CommitmentJuror).where(
            CommitmentJuror.commitment_id == open_commitment.id,
            CommitmentJuror.juror_id == voters[0].id,
        )
    )
    assert invite.scalar_one().invite_status == "revoked"


@pytest.mark.asyncio
async def test_resolution_ignores_voided_votes(db):
    mod, voters, _commitment, _result = await _seed(db)
    target = Commitment(
        author_id=mod.id,
        title="Tally target",
        measurable_condition="The tally counts live ballots only",
        deadline=datetime.now(timezone.utc) + timedelta(days=10),
        content_hash=f"hash-{uuid.uuid4()}",
        status=CommitmentStatus.IN_VERIFICATION,
        category="personal",
    )
    db.add(target)
    await db.flush()

    for index, (voter, choice) in enumerate([
        (voters[0], VoteChoice.MET),
        (voters[1], VoteChoice.MET),
        (voters[2], VoteChoice.BROKEN),
    ]):
        db.add(Vote(
            commitment_id=target.id,
            juror_id=voter.id,
            vote=choice,
        ))
    voided = Vote(
        commitment_id=target.id,
        juror_id=voters[3].id,
        vote=VoteChoice.BROKEN,
        voided_at=datetime.now(timezone.utc).replace(tzinfo=None),
        void_reason="sybil_confirmed",
    )
    db.add(voided)
    await db.commit()

    verdict = await resolve_commitment(db, target.id)

    # Two met against one live broken ballot wins; the voided broken ballot
    # would have made it a tie.
    assert verdict == CommitmentStatus.MET
    await db.refresh(target)
    assert target.status == CommitmentStatus.MET
    remaining = await db.execute(
        select(Vote).where(
            Vote.commitment_id == target.id,
            Vote.voided_at.is_not(None),
        )
    )
    assert remaining.scalar_one().id == voided.id


@pytest.mark.asyncio
async def test_voiding_a_ballot_appends_reversal_events(db):
    mod, voters, _commitment, result = await _seed(db)
    open_commitment = await _open_commitment_with_vote(db, mod, voters[0])
    accurate = ReputationEvent(
        user_id=voters[0].id,
        delta=2.0,
        reason=ReputationReason.JURY_ACCURATE,
        commitment_id=open_commitment.id,
    )
    slashed = ReputationEvent(
        user_id=voters[0].id,
        delta=-1.0,
        reason=ReputationReason.JURY_STAKE_SLASHED,
        commitment_id=open_commitment.id,
    )
    db.add_all([accurate, slashed])
    await db.commit()

    await resolve_bridging_flag(
        result.id,
        BridgingFlagDecision(action="confirm_sybil"),
        db=db,
        current_user=mod,
    )

    events = (await db.execute(
        select(ReputationEvent)
        .where(
            ReputationEvent.commitment_id == open_commitment.id,
            ReputationEvent.user_id == voters[0].id,
        )
        .order_by(ReputationEvent.created_at, ReputationEvent.id)
    )).scalars().all()
    by_id = {event.id: event for event in events}

    # The two originals are still there, unchanged.
    assert by_id[accurate.id].delta == 2.0
    assert by_id[accurate.id].reason == ReputationReason.JURY_ACCURATE
    assert by_id[slashed.id].delta == -1.0

    reversals = [
        event for event in events
        if event.reason == ReputationReason.VOIDED_BY_MODERATION
    ]
    assert len(reversals) == 2
    assert {event.reverses_event_id for event in reversals} == {accurate.id, slashed.id}
    assert sum(float(event.delta) for event in reversals) == -1.0

    # All four rows net to zero, and each reversal shares its original's
    # decay weight, so the recomputed score is exactly neutral.
    assert sum(float(event.delta) for event in events) == 0.0
    score = await recompute_reputation(db, voters[0].id)
    assert score == 0.0


@pytest.mark.asyncio
async def test_reversal_takes_the_decay_weight_of_the_original_event(db):
    _mod, voters, _commitment, _result = await _seed(db)
    user = voters[0]
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    older = ReputationEvent(
        user_id=user.id,
        delta=5.0,
        reason=ReputationReason.JURY_ACCURATE,
        created_at=now - timedelta(days=20),
    )
    original = ReputationEvent(
        user_id=user.id,
        delta=2.0,
        reason=ReputationReason.JURY_ACCURATE,
        created_at=now - timedelta(days=1),
    )
    db.add_all([older, original])
    await db.commit()
    db.add(ReputationEvent(
        user_id=user.id,
        delta=-2.0,
        reason=ReputationReason.VOIDED_BY_MODERATION,
        reverses_event_id=original.id,
        created_at=now,
    ))
    await db.commit()

    score = await recompute_reputation(db, user.id)

    decay = get_settings().reputation_decay_factor
    # The fresh reversal is weighted like its one-day-old original, so only
    # the 20-day-old 5.0 event is decayed once.
    assert score == round(0.6 * (5.0 * decay), 2)


@pytest.mark.asyncio
async def test_confirm_sybil_recomputes_other_civic_verdicts(db, monkeypatch):
    mod, voters, _commitment, result = await _seed(db)

    other = Commitment(
        author_id=mod.id,
        title="Earlier civic promise",
        measurable_condition="The earlier promise was verified",
        deadline=datetime.now(timezone.utc) - timedelta(days=5),
        content_hash=f"hash-{uuid.uuid4()}",
        status=CommitmentStatus.MET,
        category="civic",
        is_public=True,
        jury_pool_size=5,
        ward="Ward 1",
    )
    db.add(other)
    await db.flush()
    for voter in voters:
        db.add(Vote(
            commitment_id=other.id,
            juror_id=voter.id,
            vote=VoteChoice.MET,
        ))
    other_result = BridgingResult(
        commitment_id=other.id,
        verdict="met",
        applied=True,
        cluster_count=2,
        winning_clusters=2,
        clusters=[],
    )
    db.add(other_result)
    await db.commit()

    async def fake_evaluate(db, commitment, *, now=None):
        if commitment.id == other.id:
            return BridgingOutcome(
                applied=True,
                verdict="disputed",
                reason="no_cross_cluster_agreement",
                cluster_count=3,
                winning_clusters=1,
                clusters=[],
            )
        return BridgingOutcome(
            applied=True,
            verdict="met",
            reason=None,
            cluster_count=2,
            winning_clusters=2,
            clusters=[],
        )

    monkeypatch.setattr(admin_module, "evaluate_civic_commitment", fake_evaluate)

    response = await resolve_bridging_flag(
        result.id,
        BridgingFlagDecision(action="confirm_sybil"),
        db=db,
        current_user=mod,
    )

    assert response["reevaluated_commitments"] == [str(other.id)]
    refreshed = await db.get(BridgingResult, other_result.id)
    assert refreshed.verdict == "disputed"
    assert refreshed.bridging_flagged is True
    assert refreshed.reason == "sybil_reevaluation_changed"
    refreshed_commitment = await db.get(Commitment, other.id)
    assert refreshed_commitment.status == CommitmentStatus.MET


@pytest.mark.asyncio
async def test_suspended_user_token_is_rejected(db, monkeypatch):
    suspended = User(
        handle=f"s{uuid.uuid4().hex[:8]}",
        email=f"s{uuid.uuid4().hex[:6]}@t.dev",
        is_suspended=True,
    )
    db.add(suspended)
    await db.commit()

    monkeypatch.setattr(
        "app.auth.get_settings",
        lambda: Settings(dev_auth=True, environment="development"),
    )
    monkeypatch.setenv("VOUCH_DEV_AUTH", "true")
    monkeypatch.delenv("VOUCH_ENV", raising=False)
    with pytest.raises(HTTPException) as exc:
        await _dev_user(suspended.handle, db)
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
