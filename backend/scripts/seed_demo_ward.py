"""Seed one demo ward with three voting clusters.

Creates 15 users in Demo Ward 12, splits them into three clusters, and adds
10 resolved civic commitments. Every user votes on every commitment, so the
bridging matrix has enough shared ballots. Statuses come from the real
bridging evaluator, not hardcoded.

Idempotent: removes rows for handles starting with ``demo_ward_`` first.

Run:
    cd backend
    python -m scripts.seed_demo_ward
Dry run (no database):
    python -m scripts.seed_demo_ward --dry-run
"""

import asyncio
import hashlib
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, ".")

from sqlalchemy import delete, select

from app.database import AsyncSessionLocal
from app.models.bridging import BridgingResult
from app.models.commitment import (
    Commitment,
    CommitmentCategory,
    CommitmentJuror,
    CommitmentStatus,
)
from app.models.notification import Notification
from app.models.reputation import ReputationEvent
from app.models.user import User
from app.models.vote import Vote, VoteChoice
from app.services.bridging import build_histories, evaluate_bridging

WARD = "Demo Ward 12"
HANDLE_PREFIX = "demo_ward_"
CLUSTER_SIZE = 5
NOW = datetime.now(timezone.utc).replace(tzinfo=None)

CLUSTERS = ("green", "blue", "orange")

# Each commitment lists the vote for each cluster. The evaluator decides the
# final status. The mix gives verified, broken, cross-cluster-disputed, and
# no-majority cases.
PLANS = [
    {"title": "Repair 12 streetlights on Market Road", "votes": {"green": "met", "blue": "met", "orange": "broken"}},
    {"title": "Desilt the school-side drain", "votes": {"green": "met", "blue": "met", "orange": "broken"}},
    {"title": "Clear garbage blackspot near the bus stop", "votes": {"green": "met", "blue": "met", "orange": "broken"}},
    {"title": "Re-lay the ward health centre footpath", "votes": {"green": "met", "blue": "met", "orange": "broken"}},
    {"title": "Fix water pressure in Sector 4", "votes": {"green": "met", "blue": "broken", "orange": "broken"}},
    {"title": "Repair the ward park boundary wall", "votes": {"green": "met", "blue": "broken", "orange": "broken"}},
    {"title": "Restore the weekly mohalla clinic", "votes": {"green": "met", "blue": "broken", "orange": "broken"}},
    {"title": "Ration shop queue system upgrade", "votes": {"green": "met", "blue": "split", "orange": "split"}},
    {"title": "Repave the market parking area", "votes": {"green": "met", "blue": "split", "orange": "split"}},
    {"title": "Open the new ward reading room", "votes": {"green": "met", "blue": "broken", "orange": "abstain"}},
]


def _handle(cluster: str, index: int) -> str:
    return f"{HANDLE_PREFIX}{cluster}_{index}"


def demo_users() -> list[dict]:
    users = []
    for cluster in CLUSTERS:
        for index in range(1, CLUSTER_SIZE + 1):
            users.append(
                {
                    "handle": _handle(cluster, index),
                    "email": f"{HANDLE_PREFIX}{cluster}_{index}@example.in",
                    "ward": WARD,
                    "reputation_score": 20.0 + index * 3,
                    "cluster": cluster,
                }
            )
    return users


def vote_choices_for(cluster: str) -> list[str]:
    """Five ballots per cluster, including a split pattern where planned."""
    plan = PLANS
    choices: list[str] = []
    for index, item in enumerate(plan):
        choice = item["votes"][cluster]
        if choice == "split":
            # A split cluster has no majority, so it does not support either
            # side in the bridging check.
            choices.append(["met", "broken", "met", "broken", "abstain"][index % 5])
        else:
            choices.append(choice)
    return choices


def content_hash(title: str) -> str:
    return hashlib.sha256(f"demo|{WARD}|{title}".encode()).hexdigest()


async def cleanup(db) -> None:
    users = (
        await db.execute(select(User).where(User.handle.like(f"{HANDLE_PREFIX}%")))
    ).scalars().all()
    if not users:
        return
    user_ids = [user.id for user in users]
    commitment_ids = (
        await db.execute(
            select(Commitment.id).where(Commitment.author_id.in_(user_ids))
        )
    ).scalars().all()
    for statement in (
        delete(BridgingResult).where(BridgingResult.commitment_id.in_(commitment_ids)),
        delete(Vote).where(Vote.commitment_id.in_(commitment_ids)),
        delete(CommitmentJuror).where(CommitmentJuror.commitment_id.in_(commitment_ids)),
        delete(Notification).where(Notification.user_id.in_(user_ids)),
        delete(ReputationEvent).where(ReputationEvent.commitment_id.in_(commitment_ids)),
        delete(ReputationEvent).where(ReputationEvent.user_id.in_(user_ids)),
        delete(Commitment).where(Commitment.id.in_(commitment_ids)),
        delete(User).where(User.id.in_(user_ids)),
    ):
        await db.execute(statement)
    await db.commit()


async def seed(db) -> dict:
    await cleanup(db)
    users = []
    for spec in demo_users():
        user = User(
            handle=spec["handle"],
            email=spec["email"],
            ward=spec["ward"],
            reputation_score=spec["reputation_score"],
        )
        db.add(user)
        users.append(user)
    await db.flush()
    by_cluster = {
        cluster: [user for user, spec in zip(users, demo_users()) if spec["cluster"] == cluster]
        for cluster in CLUSTERS
    }
    cluster_for = {
        user.id: spec["cluster"] for user, spec in zip(users, demo_users())
    }

    commitments = []
    for index, plan in enumerate(PLANS):
        author = users[index % len(users)]
        commitment = Commitment(
            author_id=author.id,
            title=plan["title"],
            description=f"Civic promise tracked in {WARD}.",
            measurable_condition="Work completed and checked against geotagged photos and the ward work order.",
            deadline=NOW - timedelta(days=30 - index),
            content_hash=content_hash(plan["title"]),
            status=CommitmentStatus.IN_VERIFICATION,
            is_public=True,
            jury_pool_size=len(users),
            category=CommitmentCategory.CIVIC,
            official_name=f"Demo Corporator {index + 1}",
            official_role="Ward Corporator",
            ward=WARD,
            source_type="crowd",
            created_at=NOW - timedelta(days=45 - index),
        )
        db.add(commitment)
        await db.flush()
        commitments.append((commitment, plan))
        for user in users:
            db.add(
                CommitmentJuror(
                    commitment_id=commitment.id,
                    juror_id=user.id,
                    invite_status="accepted",
                )
            )

    # Every juror votes on every commitment. The cluster pattern gives each
    # pair at least 9 shared ballots.
    votes: list[Vote] = []
    for commitment, plan in commitments:
        for user in users:
            cluster = cluster_for[user.id]
            choice = plan["votes"][cluster]
            if choice == "split":
                index = users.index(user) % 5
                choice = ["met", "broken", "met", "broken", "abstain"][index]
            votes.append(
                Vote(
                    commitment_id=commitment.id,
                    juror_id=user.id,
                    vote=VoteChoice(choice),
                    reason=None if choice == "abstain" else "Reviewed the ward evidence.",
                    voted_at=NOW - timedelta(days=10),
                )
            )
    db.add_all(votes)
    await db.flush()

    all_rows = [(vote.juror_id, vote.commitment_id, vote.vote) for vote in votes]
    statuses: dict[str, int] = {}
    for commitment, _plan in commitments:
        current = [
            (juror_id, vote)
            for juror_id, commitment_id, vote in all_rows
            if commitment_id == commitment.id
        ]
        history = build_histories(
            [
                row
                for row in all_rows
                if row[1] != commitment.id
            ]
        )
        outcome = evaluate_bridging(current, history, category=commitment.category.value)
        commitment.status = CommitmentStatus(outcome.verdict)
        commitment.resolved_at = NOW - timedelta(days=2)
        db.add(
            BridgingResult(
                commitment_id=commitment.id,
                verdict=outcome.verdict,
                applied=outcome.applied,
                cluster_count=outcome.cluster_count,
                winning_clusters=outcome.winning_clusters,
                reason=outcome.reason,
                clusters=outcome.clusters,
                created_at=NOW - timedelta(days=2),
            )
        )
        statuses[outcome.verdict] = statuses.get(outcome.verdict, 0) + 1

    await db.commit()
    return {
        "ward": WARD,
        "users": len(users),
        "clusters": len(CLUSTERS),
        "commitments": len(commitments),
        "votes": len(votes),
        "statuses": statuses,
    }


def dry_run() -> None:
    users = demo_users()
    print(f"Demo ward: {WARD}")
    print(f"Users: {len(users)} ({len(CLUSTERS)} clusters x {CLUSTER_SIZE})")
    print(f"Civic commitments: {len(PLANS)}")
    print("Vote plans by cluster:")
    for cluster in CLUSTERS:
        print(f"  {cluster}: {vote_choices_for(cluster)}")


async def main() -> None:
    if "--dry-run" in sys.argv:
        dry_run()
        return
    async with AsyncSessionLocal() as db:
        result = await seed(db)
        print("Seed complete:")
        for key, value in result.items():
            print(f"  {key}: {value}")


if __name__ == "__main__":
    asyncio.run(main())
