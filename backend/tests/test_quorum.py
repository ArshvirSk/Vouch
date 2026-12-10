"""Quorum recovery after a seat is voided or revoked (SQLite)."""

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


from app.config import get_settings
from app.models.bridging import BridgingResult
from app.models.commitment import (
    Commitment,
    CommitmentJuror,
    CommitmentStatus,
    JuryPool,
)
from app.models.notification import Notification, NotificationType
from app.models.report import Report
from app.models.reputation import ReputationEvent, ReputationReason
from app.models.user import User
from app.routers.jury_invite import InviteResponseRequest, respond_to_invite
from app.services.quorum import ensure_quorum, quorum_target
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


def _user(ward: str | None = None) -> User:
    return User(
        handle=f"u{uuid.uuid4().hex[:8]}",
        email=f"u{uuid.uuid4().hex[:6]}@t.dev",
        ward=ward,
        reputation_score=50,
        created_at=datetime.now(timezone.utc).replace(tzinfo=None)
        - timedelta(days=30),
    )


async def _seed_commitment(
    db,
    *,
    public: bool = True,
    target: int | None = 3,
    accepted: int | None = None,
    category: str = "civic",
):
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
        category=category,
        is_public=public,
        jury_pool_size=target,
        ward="Ward 1" if category == "civic" else None,
    )
    db.add(commitment)
    await db.flush()
    seats = accepted if accepted is not None else (target or 2) - 1
    for _ in range(seats):
        juror = _user(ward=commitment.ward)
        db.add(juror)
        await db.flush()
        db.add(CommitmentJuror(
            commitment_id=commitment.id,
            juror_id=juror.id,
            invite_status="accepted",
        ))
    await db.commit()
    return author, commitment


async def _pending_invite(db, commitment):
    juror = _user(ward=commitment.ward)
    db.add(juror)
    await db.flush()
    db.add(CommitmentJuror(
        commitment_id=commitment.id,
        juror_id=juror.id,
        invite_status="pending",
    ))
    await db.commit()
    return juror


@pytest.mark.asyncio
async def test_quorum_target_uses_pool_size_with_a_floor_of_three(db):
    _, public_commitment = await _seed_commitment(db, target=5)
    assert await quorum_target(db, public_commitment) == 5

    _, private_commitment = await _seed_commitment(
        db, public=False, target=None, accepted=2, category="personal"
    )
    assert await quorum_target(db, private_commitment) == 2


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
async def test_empty_pool_extends_the_window_and_notifies_author_and_seats(db):
    author, commitment = await _seed_commitment(db)

    result = await ensure_quorum(db, commitment)
    await db.commit()

    hours = get_settings().vote_window_hours
    assert result["action"] == "extended"
    assert result["hours"] == hours
    refreshed = await db.get(Commitment, commitment.id)
    assert refreshed.vote_window_extended is True
    assert refreshed.voting_ends_at is not None
    expected = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=hours)
    assert abs((refreshed.voting_ends_at - expected).total_seconds()) < 60
    assert refreshed.status == CommitmentStatus.IN_VERIFICATION

    notes = (await db.execute(
        select(Notification).where(
            Notification.type == NotificationType.VOTE_OPEN,
        )
    )).scalars().all()
    recipients = {note.user_id for note in notes}
    assert author.id in recipients
    assert len(recipients) == 3  # author + two accepted jurors
    assert result["notified"] == 3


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


@pytest.mark.asyncio
async def test_decline_with_a_replacement_available_refills(db):
    _, commitment = await _seed_commitment(db)
    decliner = await _pending_invite(db, commitment)
    candidate = _user(ward="Ward 1")
    db.add(candidate)
    await db.flush()
    db.add(JuryPool(commitment_id=commitment.id, user_id=candidate.id))
    await db.commit()

    response = await respond_to_invite(
        commitment.id,
        InviteResponseRequest(decision="declined"),
        db=db,
        current_user=decliner,
    )

    assert response["invite_status"] == "declined"
    assert response["quorum"]["action"] == "refilled"
    assert response["quorum"]["added"] == 1
    replacement = await db.execute(
        select(CommitmentJuror).where(
            CommitmentJuror.commitment_id == commitment.id,
            CommitmentJuror.juror_id == candidate.id,
        )
    )
    assert replacement.scalar_one().invite_status == "pending"


@pytest.mark.asyncio
async def test_decline_with_the_single_replacement_used_extends(db):
    _, commitment = await _seed_commitment(db)
    commitment.replacement_count = 1
    decliner = await _pending_invite(db, commitment)
    await db.commit()

    response = await respond_to_invite(
        commitment.id,
        InviteResponseRequest(decision="declined"),
        db=db,
        current_user=decliner,
    )

    assert response["quorum"]["action"] == "extended"
    refreshed = await db.get(Commitment, commitment.id)
    assert refreshed.vote_window_extended is True
    assert refreshed.voting_ends_at is not None


@pytest.mark.asyncio
async def test_decline_after_extension_ends_in_quorum_lost(db):
    _, commitment = await _seed_commitment(db)
    commitment.vote_window_extended = True
    decliner = await _pending_invite(db, commitment)
    await db.commit()

    response = await respond_to_invite(
        commitment.id,
        InviteResponseRequest(decision="declined"),
        db=db,
        current_user=decliner,
    )

    assert response["quorum"]["action"] == "disputed"
    assert response["quorum"]["reason"] == "quorum_lost"
    refreshed = await db.get(Commitment, commitment.id)
    assert refreshed.status == CommitmentStatus.DISPUTED


@pytest.mark.asyncio
async def test_private_decline_also_goes_through_quorum_recovery(db):
    _, commitment = await _seed_commitment(
        db,
        public=False,
        target=None,
        accepted=1,
        category="personal",
    )
    decliner = await _pending_invite(db, commitment)

    response = await respond_to_invite(
        commitment.id,
        InviteResponseRequest(decision="declined"),
        db=db,
        current_user=decliner,
    )

    # A private jury has no pool, so the next step is the one-time extension.
    assert response["quorum"]["action"] == "extended"
    refreshed = await db.get(Commitment, commitment.id)
    assert refreshed.vote_window_extended is True


@pytest.mark.asyncio
async def test_quorum_lost_does_not_penalize_the_author(db):
    author, commitment = await _seed_commitment(db)
    author.current_streak = 5
    db.add(ReputationEvent(
        user_id=author.id,
        delta=5.0,
        reason=ReputationReason.COMMITMENT_KEPT,
        commitment_id=None,
    ))
    commitment.vote_window_extended = True
    await db.commit()

    before = await recompute_reputation(db, author.id)
    await ensure_quorum(db, commitment)
    await db.commit()
    after = await recompute_reputation(db, author.id)

    assert after == before
    refreshed = await db.get(User, author.id)
    assert refreshed.current_streak == 5
    events = (await db.execute(
        select(ReputationEvent).where(
            ReputationEvent.commitment_id == commitment.id
        )
    )).scalars().all()
    assert events == []


async def _collapse(db, author, title):
    commitment = Commitment(
        author_id=author.id,
        title=title,
        measurable_condition="The jury keeps enough seats to vote",
        deadline=datetime.now(timezone.utc) + timedelta(days=10),
        content_hash=f"hash-{uuid.uuid4()}",
        status=CommitmentStatus.IN_VERIFICATION,
        category="civic",
        is_public=True,
        jury_pool_size=3,
        ward="Ward 1",
        vote_window_extended=True,
    )
    db.add(commitment)
    await db.flush()
    return commitment


@pytest.mark.asyncio
async def test_second_quorum_loss_within_90_days_queues_a_review(db):
    author = _user()
    db.add(author)
    await db.flush()
    first = await _collapse(db, author, "First collapse")
    second = await _collapse(db, author, "Second collapse")
    await db.commit()

    result_one = await ensure_quorum(db, first)
    await db.commit()
    assert result_one["action"] == "disputed"
    assert result_one["moderation_review"] is False

    result_two = await ensure_quorum(db, second)
    await db.commit()
    assert result_two["moderation_review"] is True

    reports = (await db.execute(
        select(Report).where(Report.kind == "quorum_lost")
    )).scalars().all()
    assert len(reports) == 1
    assert reports[0].commitment_id == second.id
    assert reports[0].status == "pending"
    assert reports[0].reporter_id is None

    # Review only. No penalty event and no change to the author's streak.
    assert author.current_streak == 0
    events = (await db.execute(
        select(ReputationEvent).where(
            ReputationEvent.commitment_id.in_([first.id, second.id])
        )
    )).scalars().all()
    assert events == []


@pytest.mark.asyncio
async def test_quorum_loss_older_than_90_days_does_not_queue(db):
    author = _user()
    db.add(author)
    await db.flush()
    first = await _collapse(db, author, "Old collapse")
    second = await _collapse(db, author, "New collapse")
    await db.commit()

    await ensure_quorum(db, first)
    await db.commit()
    old = (await db.execute(
        select(BridgingResult).where(BridgingResult.commitment_id == first.id)
    )).scalar_one()
    old.created_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=100)
    await db.commit()

    result = await ensure_quorum(db, second)
    await db.commit()
    assert result["moderation_review"] is False
    reports = (await db.execute(
        select(Report).where(Report.kind == "quorum_lost")
    )).scalars().all()
    assert reports == []

