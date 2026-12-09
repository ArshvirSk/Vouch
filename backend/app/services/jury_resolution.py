"""Jury resolution service — TRD §4.3 + §4.4.

Handles:
- Determining verdict from jury votes (majority → met/broken, tie → disputed)
- Creating reputation events for author and jurors
- Updating commitment status
"""

import uuid
from datetime import datetime, timezone
from collections import Counter
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.commitment import (
    Commitment,
    CommitmentCategory,
    CommitmentStatus,
    CommitmentJuror,
    JuryPool,
)
from app.models.vote import Vote, VoteChoice
from app.models.reputation import ReputationEvent, ReputationReason
from app.models.bridging import BridgingResult
from app.services.bridging import (
    BridgingOutcome,
    JurorAccount,
    build_histories,
    evaluate_bridging,
)
from app.services.reputation_service import recompute_reputation
from app.services.verdict_history import record_snapshot


# Reputation deltas — kept simple and explainable per PRD §9
AUTHOR_MET_DELTA = 5.0
AUTHOR_BROKEN_DELTA = -5.0
JUROR_ACCURATE_DELTA = 2.0
JUROR_INACCURATE_DELTA = -2.0


async def evaluate_civic_commitment(
    db: AsyncSession,
    commitment: Commitment,
    *,
    now: datetime | None = None,
) -> BridgingOutcome:
    """Rebuild the cluster data for one civic commitment and evaluate it.

    Used both at resolution time and by the moderator re-evaluation after a
    sybil flag is confirmed, so the two paths cannot drift apart.
    """
    commitment_id = commitment.id
    moment = now or datetime.now(timezone.utc).replace(tzinfo=None)

    votes_result = await db.execute(
        select(Vote).where(
            Vote.commitment_id == commitment_id,
            Vote.voided_at.is_(None),
        )
    )
    votes = list(votes_result.scalars().all())
    voter_ids = list(dict.fromkeys(v.juror_id for v in votes))
    if not voter_ids:
        return evaluate_bridging([], {}, category=commitment.category.value)

    history_result = await db.execute(
        select(
            Vote.juror_id, Vote.commitment_id, Vote.vote, Vote.voted_at
        )
        .join(Commitment, Commitment.id == Vote.commitment_id)
        .where(
            Vote.juror_id.in_(voter_ids),
            Vote.commitment_id != commitment_id,
            Vote.voided_at.is_(None),
            Commitment.status.in_([CommitmentStatus.MET, CommitmentStatus.BROKEN]),
        )
    )
    history_rows = list(history_result.all())
    history_ids = {row[1] for row in history_rows}
    histories = build_histories(
        [(row[0], row[1], row[2]) for row in history_rows]
    )
    vote_times = {(row[0], row[1]): row[3] for row in history_rows}

    ballot_counts: dict[uuid.UUID, int] = {}
    if history_ids:
        count_result = await db.execute(
            select(
                Vote.commitment_id,
                func.count(func.distinct(Vote.juror_id)),
            )
            .where(
                Vote.commitment_id.in_(history_ids),
                Vote.voided_at.is_(None),
            )
            .group_by(Vote.commitment_id)
        )
        ballot_counts = {
            history: count for history, count in count_result.all()
        }

    from app.models.user import User

    account_result = await db.execute(
        select(
            User.id,
            User.created_at,
            User.reputation_score,
            User.bridging_excluded,
            User.is_suspended,
        ).where(User.id.in_(voter_ids))
    )
    resolved_result = await db.execute(
        select(
            Vote.juror_id,
            func.count(func.distinct(Vote.commitment_id)),
        )
        .join(Commitment, Commitment.id == Vote.commitment_id)
        .where(
            Vote.juror_id.in_(voter_ids),
            Vote.commitment_id != commitment_id,
            Vote.voided_at.is_(None),
            Commitment.status.in_([CommitmentStatus.MET, CommitmentStatus.BROKEN]),
        )
        .group_by(Vote.juror_id)
    )
    resolved_counts = {
        juror_id: count for juror_id, count in resolved_result.all()
    }
    accounts = {
        user_id: JurorAccount(
            created_at=created_at,
            reputation=float(reputation or 0),
            resolved_votes=resolved_counts.get(user_id, 0),
            excluded=excluded or suspended,
        )
        for user_id, created_at, reputation, excluded, suspended in account_result.all()
    }

    return evaluate_bridging(
        [(v.juror_id, v.vote) for v in votes],
        histories,
        category=commitment.category.value,
        accounts=accounts,
        now=moment,
        vote_times=vote_times,
        ballot_voter_counts=ballot_counts,
    )


async def resolve_commitment(
    db: AsyncSession,
    commitment_id: uuid.UUID,
) -> CommitmentStatus:
    """Run resolution logic for a commitment whose vote window has closed
    or all jurors have voted.

    Returns the final status (met/broken/disputed).
    """
    # Fetch commitment
    commitment = await db.get(Commitment, commitment_id)
    if not commitment:
        raise ValueError(f"Commitment {commitment_id} not found")

    if commitment.status not in (CommitmentStatus.IN_VERIFICATION,):
        raise ValueError(
            f"Commitment {commitment_id} is in status {commitment.status}, "
            "not eligible for resolution"
        )

    # Fetch all live votes for this commitment. Voided rows stay for the
    # audit trail but never count toward the verdict.
    votes_result = await db.execute(
        select(Vote).where(
            Vote.commitment_id == commitment_id,
            Vote.voided_at.is_(None),
        )
    )
    votes = list(votes_result.scalars().all())

    # Count votes (exclude abstains from verdict calculation)
    vote_counts = Counter()
    for v in votes:
        if v.vote != VoteChoice.ABSTAIN:
            vote_counts[v.vote] += 1

    met_count = vote_counts.get(VoteChoice.MET, 0)
    broken_count = vote_counts.get(VoteChoice.BROKEN, 0)

    # Release every bond at resolution; reserve the amounts so an inaccurate
    # ballot can be slashed below. Stakes are an off-chain reputation bond.
    pool_result = await db.execute(
        select(JuryPool).where(JuryPool.commitment_id == commitment_id)
    )
    pool_entries = {p.user_id: p for p in pool_result.scalars().all()}
    stakes = {
        juror_id: float(entry.staked_amount or 0)
        for juror_id, entry in pool_entries.items()
    }
    for entry in pool_entries.values():
        entry.staked_amount = 0.0

    # Determine verdict — TRD §4.3. Civic commitments must clear the
    # cross-cluster bridging check; personal/vendor commitments keep the
    # ordinary majority rule.
    # resolved_at is a naive-UTC column, so keep the datetime naive
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    bridging_note = ""

    if commitment.category == CommitmentCategory.CIVIC:
        outcome = await evaluate_civic_commitment(db, commitment, now=now)
        verdict = CommitmentStatus(outcome.verdict)
        if outcome.reason:
            bridging_note = f" ({outcome.reason.replace('_', ' ')})"
        db.add(BridgingResult(
            commitment_id=commitment_id,
            verdict=outcome.verdict,
            applied=outcome.applied,
            cluster_count=outcome.cluster_count,
            winning_clusters=outcome.winning_clusters,
            reason=outcome.reason,
            clusters=outcome.clusters,
            bridging_flagged=outcome.flagged,
        ))
    elif met_count > broken_count:
        verdict = CommitmentStatus.MET
    elif broken_count > met_count:
        verdict = CommitmentStatus.BROKEN
    else:
        # Tie → disputed (escalate to author + all jurors for discussion)
        verdict = CommitmentStatus.DISPUTED

    # Update commitment
    commitment.status = verdict
    commitment.resolved_at = now

    # Stage 2: final tally marker for the verdict-over-time chart.
    await record_snapshot(
        db, commitment_id,
        event_label=f"Jury verdict: {verdict.value}{bridging_note}",
        event_type="status",
    )

    # Users whose score must be refreshed immediately after this verdict.
    affected_users: set[uuid.UUID] = set()

    # Create reputation events — TRD §4.4
    if verdict in (CommitmentStatus.MET, CommitmentStatus.BROKEN):
        # Reputation belongs to the accountable party. Personal/vendor
        # commitments default to the author; civic promises only accrue to a
        # linked public figure (never to the resident who submitted them).
        accountable_id = commitment.accountable_id
        if accountable_id is None and commitment.category != CommitmentCategory.CIVIC:
            accountable_id = commitment.author_id

        if accountable_id is not None:
            affected_users.add(accountable_id)
            author_delta = AUTHOR_MET_DELTA if verdict == CommitmentStatus.MET else AUTHOR_BROKEN_DELTA
            author_reason = (
                ReputationReason.COMMITMENT_KEPT
                if verdict == CommitmentStatus.MET
                else ReputationReason.COMMITMENT_BROKEN
            )
            db.add(ReputationEvent(
                user_id=accountable_id,
                delta=author_delta,
                reason=author_reason,
                commitment_id=commitment_id,
            ))

            # Streak logic
            from app.models.user import User
            author = await db.get(User, accountable_id)
            if author:
                if verdict == CommitmentStatus.MET:
                    author.current_streak += 1
                    if author.current_streak > author.longest_streak:
                        author.longest_streak = author.current_streak
                else:
                    author.current_streak = 0

        # Juror reputation — accurate if vote matches verdict, inaccurate otherwise
        # Abstaining jurors get no reputation event (auto-abstain decision)
        for v in votes:
            if v.vote == VoteChoice.ABSTAIN:
                continue
            affected_users.add(v.juror_id)

            is_accurate = (
                (v.vote == VoteChoice.MET and verdict == CommitmentStatus.MET)
                or (v.vote == VoteChoice.BROKEN and verdict == CommitmentStatus.BROKEN)
            )
            db.add(ReputationEvent(
                user_id=v.juror_id,
                delta=JUROR_ACCURATE_DELTA if is_accurate else JUROR_INACCURATE_DELTA,
                reason=ReputationReason.JURY_ACCURATE if is_accurate else ReputationReason.JURY_INACCURATE,
                commitment_id=commitment_id,
            ))

            # Slash an inaccurate juror's reputation bond.
            stake = stakes.get(v.juror_id, 0.0)
            if not is_accurate and stake > 0:
                db.add(ReputationEvent(
                    user_id=v.juror_id,
                    delta=-stake,
                    reason=ReputationReason.JURY_STAKE_SLASHED,
                    commitment_id=commitment_id,
                ))
                entry = pool_entries.get(v.juror_id)
                if entry is not None:
                    entry.stake_slashed = stake

        # Notify the party whose promise was judged (submitter as fallback)
        from app.models.notification import Notification, NotificationType
        notify_user_id = accountable_id or commitment.author_id
        db.add(Notification(
            user_id=notify_user_id,
            type=NotificationType.RESOLUTION,
            message=f"Commitment '{commitment.title}' was resolved as {verdict.value} by the jury."
        ))

    await db.commit()

    # Refresh the public score now rather than waiting for the next scheduled
    # recompute; the profile would otherwise show the verdict without its
    # reputation until the job runs.
    for user_id in affected_users:
        await recompute_reputation(db, user_id)

    return verdict
