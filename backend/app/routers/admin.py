"""Admin/seed endpoint for testing the full commitment lifecycle.

NOT for production use — enables manual triggering of background jobs
and seeding test data for the complete lifecycle flow.
"""

import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.auth import require_moderator
from app.models.user import User
from app.models.bridging import BridgingResult
from app.models.commitment import (
    Commitment,
    CommitmentCategory,
    CommitmentJuror,
    CommitmentStatus,
)
from app.models.reputation import ReputationEvent, ReputationReason
from app.models.vote import Vote
from app.services.jury_resolution import evaluate_civic_commitment
from app.services.reputation_service import recompute_reputation
from app.services.quorum import ensure_quorum
from app.services.verdict_history import record_snapshot
from app.jobs.deadline_checker import check_deadlines
from app.jobs.reputation_recompute import run_reputation_recompute
from app.tasks.anchor import anchor_pending_commitments
from app.tasks.jury_selection import select_public_juries
from app.tasks.anchor_reputation import anchor_reputations
from app.services.milestone_service import check_milestones
from app.services.notification_delivery import deliver_pending_notifications

router = APIRouter(prefix="/admin", tags=["admin"])


class BridgingFlagDecision(BaseModel):
    action: str = Field(pattern="^(clear|confirm_sybil|suspend_accounts)$")


OPEN_STATUSES = (
    CommitmentStatus.OPEN,
    CommitmentStatus.EVIDENCE_SUBMITTED,
    CommitmentStatus.IN_VERIFICATION,
)


async def _void_open_ballots(
    db: AsyncSession,
    juror_ids: set[uuid.UUID],
    *,
    moderator_id: uuid.UUID,
    reason: str,
) -> tuple[int, set[uuid.UUID]]:
    """Void the live ballots these jurors cast on commitments still open.

    The vote rows stay in the table. Quorum counts, tallies and bridging read
    only rows with ``voided_at`` set to null. Returns the voided count and the
    affected commitment ids so the caller can restore quorum.
    """
    if not juror_ids:
        return 0, set()
    rows = await db.execute(
        select(Vote)
        .join(Commitment, Commitment.id == Vote.commitment_id)
        .where(
            Vote.juror_id.in_(juror_ids),
            Vote.voided_at.is_(None),
            Commitment.status.in_(OPEN_STATUSES),
        )
    )
    votes = list(rows.scalars().all())
    if not votes:
        return 0, set()
    voided_at = datetime.now(timezone.utc).replace(tzinfo=None)
    commitment_ids = {vote.commitment_id for vote in votes}
    for vote in votes:
        vote.voided_at = voided_at
        vote.voided_by = moderator_id
        vote.void_reason = reason
    invites = await db.execute(
        select(CommitmentJuror).where(
            CommitmentJuror.juror_id.in_(juror_ids),
            CommitmentJuror.commitment_id.in_(commitment_ids),
        )
    )
    for invite in invites.scalars().all():
        invite.invite_status = "revoked"
    # A voided ballot earns and loses no reputation. Reputation events are
    # append-only, so each juror event gets a compensating row instead of
    # being deleted; recompute_reputation sums both rows to zero.
    for commitment_id in commitment_ids:
        originals = (await db.execute(
            select(ReputationEvent).where(
                ReputationEvent.commitment_id == commitment_id,
                ReputationEvent.user_id.in_(juror_ids),
                ReputationEvent.reason.in_([
                    ReputationReason.JURY_ACCURATE,
                    ReputationReason.JURY_INACCURATE,
                    ReputationReason.JURY_STAKE_SLASHED,
                ]),
            )
        )).scalars().all()
        for original in originals:
            already = await db.execute(
                select(ReputationEvent.id).where(
                    ReputationEvent.reverses_event_id == original.id
                )
            )
            if already.first() is not None:
                continue
            db.add(ReputationEvent(
                user_id=original.user_id,
                delta=-float(original.delta),
                reason=ReputationReason.VOIDED_BY_MODERATION,
                commitment_id=original.commitment_id,
                reverses_event_id=original.id,
            ))
    return len(votes), commitment_ids


async def _recompute_supported_verdicts(
    db: AsyncSession,
    juror_ids: set[uuid.UUID],
    *,
    skip_commitment_id: uuid.UUID,
) -> list[str]:
    """Re-evaluate other civic verdicts these accounts supported.

    The commitment status is not rewritten here: a changed cluster result is
    flagged for moderator review instead of silently rewriting history.
    """
    if not juror_ids:
        return []
    rows = await db.execute(
        select(Commitment.id)
        .join(Vote, Vote.commitment_id == Commitment.id)
        .where(
            Vote.juror_id.in_(juror_ids),
            Vote.voided_at.is_(None),
            Commitment.category == CommitmentCategory.CIVIC,
            Commitment.status.in_([CommitmentStatus.MET, CommitmentStatus.BROKEN]),
            Commitment.id != skip_commitment_id,
        )
        .group_by(Commitment.id)
    )
    changed: list[str] = []
    for (commitment_id,) in rows.all():
        commitment = await db.get(Commitment, commitment_id)
        if commitment is None:
            continue
        outcome = await evaluate_civic_commitment(db, commitment)
        if outcome.verdict == commitment.status.value:
            continue
        stored_result = await db.execute(
            select(BridgingResult)
            .where(BridgingResult.commitment_id == commitment_id)
            .order_by(BridgingResult.created_at.desc())
            .limit(1)
        )
        stored = stored_result.scalar_one_or_none()
        if stored is not None:
            stored.verdict = outcome.verdict
            stored.applied = outcome.applied
            stored.cluster_count = outcome.cluster_count
            stored.winning_clusters = outcome.winning_clusters
            stored.clusters = outcome.clusters
            stored.bridging_flagged = True
            stored.reason = "sybil_reevaluation_changed"
        changed.append(str(commitment_id))
    return changed


@router.post("/run-jobs")
async def run_background_jobs(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_moderator),
):
    """Manually trigger background jobs — deadline checker + reputation recompute.

    In production, these would be triggered by Redis/APScheduler/cron.
    """
    deadline_results = await check_deadlines(db)
    reputation_results = await run_reputation_recompute(db)
    notification_results = await deliver_pending_notifications(db)

    return {
        "deadline_checker": deadline_results,
        "reputation_recompute": reputation_results,
        "notification_delivery": notification_results,
    }


@router.post("/run-phase5-jobs")
async def run_phase5_jobs(
    current_user: User = Depends(require_moderator),
):
    """Manually trigger the Phase 5 background jobs (own sessions):

    - select_public_juries: assigns stake-weighted jurors to public
      commitments whose deadline has passed.
    - anchor_pending_commitments: computes a Merkle root over unanchored
      commitments and anchors it on Polygon.
    """
    await select_public_juries()
    await anchor_pending_commitments()
    return {"status": "ok"}


@router.post("/run-phase3-jobs")
async def run_phase3_jobs(
    current_user: User = Depends(require_moderator),
):
    """Manually trigger the Phase 3 on-chain jobs (own sessions):

    - anchor_reputations: recomputes reputation scores and publishes
      backend-signed attestations to the VouchReputation contract.
    """
    result = await anchor_reputations()
    milestone_result = await check_milestones()
    return {"status": "ok", "reputation_anchoring": result, "milestone_check": milestone_result}


@router.post("/bridging-flags/{flag_id}/resolve")
async def resolve_bridging_flag(
    flag_id: uuid.UUID,
    req: BridgingFlagDecision,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_moderator),
):
    """Clear or confirm one anti-sybil bridging flag.

    ``confirm_sybil`` excludes the flagged cluster members from future cluster
    support. ``suspend_accounts`` also blocks them from jury pools. Raw vote
    majorities are not changed by exclusion; only cluster verification is.
    """
    row = await db.get(BridgingResult, flag_id)
    if not row:
        raise HTTPException(status_code=404, detail="Bridging flag not found")
    if not row.bridging_flagged:
        raise HTTPException(status_code=409, detail="Bridging result is not flagged")

    juror_ids: set[uuid.UUID] = set()
    for cluster in row.clusters or []:
        for raw_id in cluster.get("juror_ids", []):
            try:
                juror_ids.add(uuid.UUID(str(raw_id)))
            except (ValueError, TypeError):
                continue

    if req.action == "clear":
        row.bridging_flagged = False
        row.reason = None
        await db.commit()
        return {"id": str(row.id), "action": "clear", "status": "cleared"}

    row.bridging_flagged = False
    row.verdict = CommitmentStatus.DISPUTED.value
    row.reason = "sybil_confirmed"
    commitment = await db.get(Commitment, row.commitment_id)
    if commitment is not None:
        commitment.status = CommitmentStatus.DISPUTED

    accounts = []
    if juror_ids:
        result = await db.execute(select(User).where(User.id.in_(juror_ids)))
        accounts = list(result.scalars().all())
    for account in accounts:
        account.bridging_excluded = True
        if req.action == "suspend_accounts":
            account.is_suspended = True

    await db.flush()
    voided_ballots, affected_commitments = await _void_open_ballots(
        db,
        juror_ids,
        moderator_id=current_user.id,
        reason=(
            "sybil_confirmed"
            if req.action == "confirm_sybil"
            else "account_suspended"
        ),
    )
    quorum: list[dict] = []
    for commitment_id in affected_commitments:
        target = await db.get(Commitment, commitment_id)
        if target is not None:
            quorum.append(await ensure_quorum(db, target))
    reevaluated: list[str] = []
    if req.action == "confirm_sybil":
        reevaluated = await _recompute_supported_verdicts(
            db, juror_ids, skip_commitment_id=row.commitment_id
        )

    await db.commit()
    for juror_id in juror_ids:
        await recompute_reputation(db, juror_id)
    return {
        "id": str(row.id),
        "action": req.action,
        "status": "confirmed",
        "verdict": row.verdict,
        "excluded_accounts": len(accounts),
        "suspended_accounts": len(accounts) if req.action == "suspend_accounts" else 0,
        "voided_open_ballots": voided_ballots,
        "quorum": quorum,
        "reevaluated_commitments": reevaluated,
    }


WAITING_RESOLVE_DAYS = 7


@router.get("/commitments/waiting", response_model=list[dict])
async def list_waiting_commitments(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_moderator),
):
    """List appeals that wait for a large enough jury pool, oldest first.

    ``can_resolve`` turns true after the seven-day window, when a moderator may
    end the wait by hand.
    """
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    rows = await db.execute(
        select(Commitment)
        .where(Commitment.status == CommitmentStatus.WAITING_FOR_JURORS)
        .order_by(Commitment.waiting_for_jurors_since.asc())
        .limit(200)
    )
    items: list[dict] = []
    for commitment in rows.scalars().all():
        since = commitment.waiting_for_jurors_since
        category = getattr(commitment.category, "value", commitment.category)
        items.append({
            "id": str(commitment.id),
            "title": commitment.title,
            "category": category,
            "waiting_since": since.isoformat() if since else None,
            "days_waiting": (now - since).days if since else 0,
            "can_resolve": (
                since is not None
                and since <= now - timedelta(days=WAITING_RESOLVE_DAYS)
            ),
        })
    return items


@router.post("/commitments/{commitment_id}/resolve-waiting")
async def resolve_waiting_commitment(
    commitment_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_moderator),
):
    """Resolve an appeal that has waited seven days for enough jurors.

    The commitment goes to disputed with reason ``waiting_for_jurors_timeout``.
    No reputation event is written, so the author is not penalized.
    """
    commitment = await db.get(Commitment, commitment_id)
    if commitment is None:
        raise HTTPException(status_code=404, detail="Commitment not found")
    if commitment.status != CommitmentStatus.WAITING_FOR_JURORS:
        raise HTTPException(
            status_code=409,
            detail="Commitment is not waiting for jurors",
        )

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    since = commitment.waiting_for_jurors_since
    if since is None or since > now - timedelta(days=WAITING_RESOLVE_DAYS):
        raise HTTPException(
            status_code=409,
            detail=(
                "This appeal can be resolved by hand only after "
                f"{WAITING_RESOLVE_DAYS} days of waiting for jurors"
            ),
        )

    commitment.status = CommitmentStatus.DISPUTED
    commitment.resolved_at = now
    commitment.waiting_for_jurors_since = None
    commitment.voting_ends_at = None
    await record_snapshot(
        db,
        commitment.id,
        event_label="Jury verdict: disputed (waiting_for_jurors_timeout)",
        event_type="status",
    )
    await db.commit()
    return {
        "id": str(commitment.id),
        "status": commitment.status.value,
        "reason": "waiting_for_jurors_timeout",
    }

