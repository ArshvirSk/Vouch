"""Run a scheduled job on only one API process at a time.

Every process that starts the API also starts the scheduler. Without a lock,
two processes would run the same five-minute deadline pass and the same hourly
anchoring pass, which can seat a jury twice or send a notification twice.

On PostgreSQL a session-level advisory lock makes the job a no-op while another
process holds the same key. The connection stays checked out for the length of
the job, so the lock is released even when the job raises. Other databases
(SQLite in tests) run the job directly.
"""

import hashlib
import logging
from typing import Any, Awaitable, Callable

from sqlalchemy import text

from app.database import engine

logger = logging.getLogger(__name__)


def lock_key(name: str) -> int:
    """Return a stable signed 64-bit key for a job name."""
    digest = hashlib.sha256(name.encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big", signed=True)


async def run_exclusive(
    name: str, job: Callable[[], Awaitable[Any]]
) -> Any | None:
    """Run ``job`` unless another process already runs it.

    Returns the job result, or None when the lock is held elsewhere.
    """
    if engine.dialect.name != "postgresql":
        return await job()

    key = lock_key(name)
    async with engine.connect() as conn:
        acquired = (
            await conn.execute(
                text("SELECT pg_try_advisory_lock(:key)"), {"key": key}
            )
        ).scalar()
        if not acquired:
            logger.info("Skipping job %s: another process holds the lock", name)
            return None
        try:
            return await job()
        finally:
            await conn.execute(
                text("SELECT pg_advisory_unlock(:key)"), {"key": key}
            )
