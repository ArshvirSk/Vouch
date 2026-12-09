"""Pilot metrics for civic bridging.

Moderator-only report: how often bridging decides a civic verdict, how many
ballots a juror casts on average, and how many accounts per ward can be used
for clustering with the same eligibility floors as the bridging service.
"""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import require_moderator
from app.database import get_db
from app.models.bridging import BridgingResult
from app.models.commitment import Commitment, CommitmentCategory, CommitmentStatus
from app.models.user import User
from app.models.vote import Vote
from app.services.bridging import JurorAccount, is_eligible

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/bridging-metrics")
async def bridging_metrics(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_moderator),
):
    """Return the pilot bridging metrics."""
    civic_results = await db.execute(
        select(func.count())
        .select_from(BridgingResult)
        .join(Commitment, Commitment.id == BridgingResult.commitment_id)
        .where(Commitment.category == CommitmentCategory.CIVIC)
    )
    total = civic_results.scalar() or 0
    applied_results = await db.execute(
        select(func.count())
        .select_from(BridgingResult)
        .join(Commitment, Commitment.id == BridgingResult.commitment_id)
        .where(
            Commitment.category == CommitmentCategory.CIVIC,
            BridgingResult.applied.is_(True),
        )
    )
    applied = applied_results.scalar() or 0

    ballot_results = await db.execute(
        select(func.count())
        .select_from(Vote)
        .join(Commitment, Commitment.id == Vote.commitment_id)
        .where(
            Commitment.category == CommitmentCategory.CIVIC,
            Vote.voided_at.is_(None),
        )
    )
    ballots = ballot_results.scalar() or 0
    juror_results = await db.execute(
        select(func.count(func.distinct(Vote.juror_id)))
        .select_from(Vote)
        .join(Commitment, Commitment.id == Vote.commitment_id)
        .where(
            Commitment.category == CommitmentCategory.CIVIC,
            Vote.voided_at.is_(None),
        )
    )
    jurors = juror_results.scalar() or 0

    users_result = await db.execute(
        select(
            User.id,
            User.ward,
            User.created_at,
            User.reputation_score,
            User.bridging_excluded,
            User.is_suspended,
        ).where(User.ward.is_not(None))
    )
    resolved_result = await db.execute(
        select(
            Vote.juror_id,
            func.count(func.distinct(Vote.commitment_id)),
        )
        .join(Commitment, Commitment.id == Vote.commitment_id)
        .where(
            Commitment.category == CommitmentCategory.CIVIC,
            Vote.voided_at.is_(None),
            Commitment.status.in_([CommitmentStatus.MET, CommitmentStatus.BROKEN]),
        )
        .group_by(Vote.juror_id)
    )
    resolved_counts = {
        juror_id: count for juror_id, count in resolved_result.all()
    }

    now = datetime.now(timezone.utc)
    by_ward: dict[str, int] = {}
    for user_id, ward, created_at, reputation, excluded, suspended in users_result.all():
        account = JurorAccount(
            created_at=created_at,
            reputation=float(reputation or 0),
            resolved_votes=resolved_counts.get(user_id, 0),
            excluded=bool(excluded or suspended),
        )
        if is_eligible(account, now):
            by_ward[ward] = by_ward.get(ward, 0) + 1

    return {
        "civic_verdicts": total,
        "bridging_applied": applied,
        "bridging_applied_pct": round(100.0 * applied / total, 2) if total else 0.0,
        "average_ballots_per_juror": round(ballots / jurors, 2) if jurors else 0.0,
        "eligible_jurors_by_ward": [
            {"ward": ward, "eligible_jurors": count}
            for ward, count in sorted(by_ward.items())
        ],
    }
