"""Retry jury selection for appeals waiting on the pool.

An appeal after a quorum collapse waits as ``waiting_for_jurors`` until the
pool can seat a full fresh jury. This job runs on every scheduler tick.
"""

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import AsyncSessionLocal
from app.models.commitment import Commitment, CommitmentStatus
from app.models.notification import Notification, NotificationType
from app.services.quorum import _draw_from_pool, eligible_pool_rows, quorum_target

logger = logging.getLogger(__name__)


async def _retry(db: AsyncSession) -> dict:
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    window_hours = get_settings().vote_window_hours
    seated = 0
    still_waiting = 0

    rows = (await db.execute(
        select(Commitment).where(
            Commitment.status == CommitmentStatus.WAITING_FOR_JURORS
        )
    )).scalars().all()

    for commitment in rows:
        target = await quorum_target(db, commitment)
        eligible = await eligible_pool_rows(db, commitment)
        if len(eligible) < target:
            still_waiting += 1
            continue

        await _draw_from_pool(db, commitment, target)
        commitment.status = CommitmentStatus.IN_VERIFICATION
        commitment.waiting_for_jurors_since = None
        commitment.voting_ends_at = now + timedelta(hours=window_hours)
        db.add(Notification(
            user_id=commitment.author_id,
            type=NotificationType.VOTE_OPEN,
            message=(
                f"The new jury for '{commitment.title}' is seated. "
                f"Voting is open for {window_hours} hours."
            ),
            link=f"/commitment/{commitment.id}",
        ))
        seated += 1

    await db.commit()
    if seated or still_waiting:
        logger.info(
            "Waiting appeals: %d seated, %d still waiting", seated, still_waiting
        )
    return {"seated": seated, "still_waiting": still_waiting}


async def retry_waiting_appeals(db: AsyncSession | None = None) -> dict:
    """Seat juries for waiting appeals. Pass a session in tests."""
    if db is not None:
        return await _retry(db)
    async with AsyncSessionLocal() as session:
        return await _retry(session)
