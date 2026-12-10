"""Quorum recovery after a seat is voided, revoked or declined.

Order of attempts, once per call:
1. Fill the missing seats from the commitment's jury pool and notify them.
2. If the pool cannot fill them, extend the voting window once by the
   configured vote window and notify the author and every seated juror.
3. If the commitment is already extended and still short, resolve it as
   disputed with reason ``quorum_lost``. No reputation event is written for
   the collapse, so the author and the jurors are not penalized.
"""

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models.bridging import BridgingResult
from app.models.commitment import (
    Commitment,
    CommitmentCategory,
    CommitmentJuror,
    CommitmentStatus,
    JuryPool,
)
from app.models.notification import Notification, NotificationType
from app.models.report import Report
from app.models.user import User
from app.services.jury_weighting import juror_weight, weighted_pick_without_replacement
from app.services.verdict_history import record_snapshot

MIN_QUORUM_SEATS = 3
MIN_PRIVATE_SEATS = 2
QUORUM_LOSS_WINDOW_DAYS = 90
ACTIVE_SEAT_STATUSES = ("accepted", "pending")


async def quorum_target(db: AsyncSession, commitment: Commitment) -> int:
    """Seats this commitment needs before a verdict can be trusted.

    Public juries use their declared pool size. A private jury keeps the size
    it was created with: the live seats plus declined seats, minus invites
    that only exist as replacements.
    """
    if commitment.jury_pool_size:
        return max(MIN_QUORUM_SEATS, int(commitment.jury_pool_size))
    result = await db.execute(
        select(func.count())
        .select_from(CommitmentJuror)
        .where(
            CommitmentJuror.commitment_id == commitment.id,
            CommitmentJuror.invite_status != "revoked",
        )
    )
    return max(
        MIN_PRIVATE_SEATS,
        (result.scalar() or 0) - (commitment.replacement_count or 0),
    )


async def seated_count(db: AsyncSession, commitment_id: uuid.UUID) -> int:
    """Count live seats. Revoked seats and voided ballots do not count."""
    result = await db.execute(
        select(func.count())
        .select_from(CommitmentJuror)
        .where(
            CommitmentJuror.commitment_id == commitment_id,
            CommitmentJuror.invite_status.in_(ACTIVE_SEAT_STATUSES),
        )
    )
    return result.scalar() or 0


async def eligible_pool_rows(
    db: AsyncSession, commitment: Commitment
) -> list[tuple[JuryPool, User]]:
    """Pool members who may take a seat: never seated before, eligible."""
    pool_rows = list((await db.execute(
        select(JuryPool, User)
        .join(User, User.id == JuryPool.user_id)
        .where(JuryPool.commitment_id == commitment.id)
    )).all())

    invited = {
        juror_id
        for (juror_id,) in (await db.execute(
            select(CommitmentJuror.juror_id).where(
                CommitmentJuror.commitment_id == commitment.id
            )
        )).all()
    }
    pool_rows = [
        (entry, user)
        for entry, user in pool_rows
        if user.id not in invited
        and user.id != commitment.author_id
        and not user.is_suspended
        and not user.bridging_excluded
    ]
    if commitment.category == CommitmentCategory.CIVIC and commitment.ward:
        wanted = commitment.ward.strip().lower()
        pool_rows = [
            (entry, user)
            for entry, user in pool_rows
            if user.ward and user.ward.strip().lower() == wanted
        ]
    return pool_rows


async def _draw_from_pool(
    db: AsyncSession, commitment: Commitment, need: int
) -> int:
    """Add up to ``need`` pool members as pending jurors. Returns the count."""
    pool_rows = await eligible_pool_rows(db, commitment)
    if not pool_rows:
        return 0

    count = min(need, len(pool_rows))
    chosen = weighted_pick_without_replacement(
        [entry for entry, _ in pool_rows],
        [
            juror_weight(
                max(0.0, float(entry.staked_amount or 0)),
                float(user.reputation_score or 0),
            )
            for entry, user in pool_rows
        ],
        count,
    )
    chosen_ids = [entry.user_id for entry in chosen]
    for entry, user in pool_rows:
        if user.id not in chosen_ids:
            continue
        db.add(CommitmentJuror(
            commitment_id=commitment.id,
            juror_id=user.id,
            invite_status="pending",
        ))
        db.add(Notification(
            user_id=user.id,
            type=NotificationType.INVITE,
            message=(
                f"You have been seated on the jury for '{commitment.title}' "
                "after a seat was voided."
            ),
            link=f"/commitment/{commitment.id}",
        ))
    return count


async def _notify_extension(
    db: AsyncSession, commitment: Commitment, hours: int, until: datetime
) -> int:
    """Tell the author and every seated juror about the longer window."""
    recipients: list[uuid.UUID] = [commitment.author_id]
    seats = await db.execute(
        select(CommitmentJuror.juror_id).where(
            CommitmentJuror.commitment_id == commitment.id,
            CommitmentJuror.invite_status.in_(ACTIVE_SEAT_STATUSES),
        )
    )
    recipients.extend(juror_id for (juror_id,) in seats.all())
    sent = 0
    for user_id in dict.fromkeys(recipients):
        db.add(Notification(
            user_id=user_id,
            type=NotificationType.VOTE_OPEN,
            message=(
                f"The voting window for '{commitment.title}' was extended by "
                f"{hours} hours after a jury seat was lost. Voting now closes "
                f"{until.isoformat(timespec='minutes')} UTC."
            ),
            link=f"/commitment/{commitment.id}",
        ))
        sent += 1
    return sent


async def _open_quorum_loss_review(
    db: AsyncSession, commitment: Commitment, now: datetime
) -> bool:
    """Queue a repeat quorum collapse for a moderator. No penalty is applied."""
    since = now - timedelta(days=QUORUM_LOSS_WINDOW_DAYS)
    prior = (await db.execute(
        select(func.count())
        .select_from(BridgingResult)
        .join(Commitment, Commitment.id == BridgingResult.commitment_id)
        .where(
            Commitment.author_id == commitment.author_id,
            BridgingResult.reason == "quorum_lost",
            BridgingResult.commitment_id != commitment.id,
            BridgingResult.created_at >= since,
        )
    )).scalar() or 0
    if prior < 1:
        return False
    existing = await db.execute(
        select(Report.id).where(
            Report.commitment_id == commitment.id,
            Report.kind == "quorum_lost",
        )
    )
    if existing.first() is not None:
        return False
    db.add(Report(
        reporter_id=None,
        kind="quorum_lost",
        commitment_id=commitment.id,
        reason=(
            f"Repeat quorum collapse: this author had {prior} quorum_lost "
            f"verdict(s) in the last {QUORUM_LOSS_WINDOW_DAYS} days."
        ),
        status="pending",
    ))
    return True


async def ensure_quorum(db: AsyncSession, commitment: Commitment) -> dict:
    """Restore quorum or resolve the commitment. Caller commits."""
    target = await quorum_target(db, commitment)
    seats = await seated_count(db, commitment.id)
    if seats >= target:
        return {
            "commitment_id": str(commitment.id),
            "action": "ok",
            "seats": seats,
            "target": target,
        }

    added = await _draw_from_pool(db, commitment, target - seats)
    seats += added
    if seats >= target:
        return {
            "commitment_id": str(commitment.id),
            "action": "refilled",
            "added": added,
            "seats": seats,
            "target": target,
        }

    if commitment.status != CommitmentStatus.IN_VERIFICATION:
        return {
            "commitment_id": str(commitment.id),
            "action": "awaiting_verification",
            "added": added,
            "seats": seats,
            "target": target,
        }

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if not commitment.vote_window_extended:
        hours = get_settings().vote_window_hours
        commitment.vote_window_extended = True
        commitment.voting_ends_at = now + timedelta(hours=hours)
        notified = await _notify_extension(
            db, commitment, hours, commitment.voting_ends_at
        )
        return {
            "commitment_id": str(commitment.id),
            "action": "extended",
            "added": added,
            "seats": seats,
            "target": target,
            "hours": hours,
            "notified": notified,
            "voting_ends_at": commitment.voting_ends_at.isoformat(),
        }

    commitment.status = CommitmentStatus.DISPUTED
    commitment.resolved_at = now
    await record_snapshot(
        db,
        commitment.id,
        event_label="Jury verdict: disputed (quorum_lost)",
        event_type="status",
    )
    if commitment.category == CommitmentCategory.CIVIC:
        db.add(BridgingResult(
            commitment_id=commitment.id,
            verdict=CommitmentStatus.DISPUTED.value,
            applied=False,
            cluster_count=0,
            winning_clusters=0,
            reason="quorum_lost",
            clusters=[],
        ))
    await db.flush()
    review = await _open_quorum_loss_review(db, commitment, now)
    return {
        "commitment_id": str(commitment.id),
        "action": "disputed",
        "reason": "quorum_lost",
        "added": added,
        "seats": seats,
        "target": target,
        "moderation_review": review,
    }
