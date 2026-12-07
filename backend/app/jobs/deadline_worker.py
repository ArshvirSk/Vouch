"""Deadline worker — Phase 5.

Background scheduler that runs every 5 minutes to:
1. Transition commitments past their deadline realistically.
2. Send reminder notifications to jurors.
3. Auto-resolve in_verification commitments whose 72h vote window has
   closed (without this on the scheduler, in_verification rows pile up).

Accountability rules:
- A private commitment with no evidence expires and its owner loses
  reputation. Silence must cost something.
- A public/civic promise never silently expires: it moves to a jury, which
  decides whether the absence of evidence means the promise was broken.
"""

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, or_

from app.config import get_settings
from app.database import AsyncSessionLocal
from app.models.commitment import (
    Commitment,
    CommitmentCategory,
    CommitmentJuror,
    CommitmentStatus,
)
from app.models.notification import Notification, NotificationType
from app.models.reputation import ReputationEvent, ReputationReason
from app.models.user import User
from app.services.jury_resolution import resolve_commitment
from app.services.verdict_history import record_snapshot

logger = logging.getLogger(__name__)

EXPIRED_DELTA = -5.0


def _accountable_user_id(commitment: Commitment):
    """The user whose reputation should move for this commitment."""
    if commitment.accountable_id is not None:
        return commitment.accountable_id
    if commitment.category != CommitmentCategory.CIVIC:
        return commitment.author_id
    return None


async def _open_voting(db, commitment: Commitment, *, label: str) -> None:
    """Move a commitment into the voting window and notify its jurors."""
    commitment.status = CommitmentStatus.IN_VERIFICATION
    await record_snapshot(
        db, commitment.id, event_label=label, event_type="status", juror_count=0
    )

    jurors_result = await db.execute(
        select(CommitmentJuror).where(CommitmentJuror.commitment_id == commitment.id)
    )
    for juror in jurors_result.scalars().all():
        db.add(Notification(
            user_id=juror.juror_id,
            type=NotificationType.VOTE_REMINDER,
            message=(
                f"Voting is now open for '{commitment.title}'. "
                "Please review the evidence and cast your vote."
            ),
        ))


async def _expire_commitment(db, commitment: Commitment, now: datetime) -> None:
    """Expire a private commitment and apply the reputation penalty."""
    commitment.status = CommitmentStatus.EXPIRED
    commitment.resolved_at = now

    target_id = _accountable_user_id(commitment)
    if target_id is not None:
        db.add(ReputationEvent(
            user_id=target_id,
            delta=EXPIRED_DELTA,
            reason=ReputationReason.COMMITMENT_EXPIRED,
            commitment_id=commitment.id,
        ))
        owner = await db.get(User, target_id)
        if owner:
            owner.current_streak = 0

        if target_id != commitment.author_id:
            db.add(Notification(
                user_id=target_id,
                type=NotificationType.RESOLUTION,
                message=(
                    f"Commitment '{commitment.title}' expired without evidence, "
                    "and your reputation was adjusted."
                ),
            ))

    db.add(Notification(
        user_id=commitment.author_id,
        type=NotificationType.RESOLUTION,
        message=(
            f"Your commitment '{commitment.title}' has expired — "
            "no evidence was submitted before the deadline."
        ),
    ))
    await record_snapshot(
        db, commitment.id, event_label="Expired without evidence", event_type="status"
    )
    logger.info("Commitment %s expired (no evidence)", commitment.id)


async def process_deadlines():
    """Main deadline processing loop. Called by APScheduler every 5 minutes."""
    async with AsyncSessionLocal() as db:
        # Use naive UTC datetime to match SQLAlchemy's default DateTime behavior
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        logger.info("Deadline worker running at %s", now.isoformat())

        changed = 0

        # 1. OPEN commitments past deadline
        open_past = await db.execute(
            select(Commitment).where(
                Commitment.status == CommitmentStatus.OPEN,
                Commitment.deadline < now,
            )
        )
        for commitment in open_past.scalars().all():
            if commitment.is_public:
                # A public promise is judged, never quietly dropped.
                await _open_voting(
                    db, commitment, label="Voting opened (deadline passed)"
                )
                logger.info(
                    "Public commitment %s moved to verification at deadline", commitment.id
                )
            else:
                await _expire_commitment(db, commitment, now)
            changed += 1

        # 2. EVIDENCE_SUBMITTED commitments past deadline → IN_VERIFICATION
        verification_result = await db.execute(
            select(Commitment).where(
                Commitment.status == CommitmentStatus.EVIDENCE_SUBMITTED,
                Commitment.deadline < now,
            )
        )
        for commitment in verification_result.scalars().all():
            await _open_voting(db, commitment, label="Voting opened")
            logger.info("Commitment %s moved to in_verification", commitment.id)
            changed += 1

        if changed:
            await db.commit()
            logger.info("Processed %d deadline transitions", changed)
        else:
            logger.debug("No commitments to process")

        # 3. Auto-resolve in_verification commitments whose vote window has
        # expired — resolve_commitment commits per commitment.
        vote_window = timedelta(hours=get_settings().vote_window_hours)
        vote_window_expired = await db.execute(
            select(Commitment).where(
                Commitment.status == CommitmentStatus.IN_VERIFICATION,
                or_(
                    # Appeal re-hearings use their own explicit end time.
                    (Commitment.voting_ends_at.isnot(None))
                    & (Commitment.voting_ends_at <= now),
                    (Commitment.voting_ends_at.is_(None))
                    & (Commitment.deadline + vote_window <= now),
                ),
            )
        )
        resolved = 0
        for commitment in vote_window_expired.scalars().all():
            try:
                await resolve_commitment(db, commitment.id)
                await record_snapshot(
                    db, commitment.id,
                    event_label=f"Auto-resolved after vote window ({commitment.status.value})",
                    event_type="status",
                )
                resolved += 1
            except ValueError:
                # Already resolved or invalid state — skip
                pass
        if resolved:
            logger.info("Auto-resolved %d commitments after vote window", resolved)
