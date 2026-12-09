"""Public cross-cluster bridging results for a commitment."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.bridging import BridgingResult
from app.models.commitment import Commitment

router = APIRouter(prefix="/commitments", tags=["bridging"])


def _result(row: BridgingResult) -> dict:
    return {
        "id": str(row.id),
        "commitment_id": str(row.commitment_id),
        "verdict": row.verdict,
        "applied": row.applied,
        "cluster_count": row.cluster_count,
        "winning_clusters": row.winning_clusters,
        "reason": row.reason,
        "bridging_flagged": row.bridging_flagged,
        "clusters": row.clusters,
        "created_at": row.created_at.isoformat(),
    }


@router.get("/{commitment_id}/bridging")
async def get_bridging(
    commitment_id: uuid.UUID,
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    """Return the latest bridging result and its resolution history."""
    commitment = await db.get(Commitment, commitment_id)
    if not commitment:
        raise HTTPException(status_code=404, detail="Commitment not found")

    result = await db.execute(
        select(BridgingResult)
        .where(BridgingResult.commitment_id == commitment_id)
        .order_by(BridgingResult.created_at.desc(), BridgingResult.id.desc())
        .limit(limit)
    )
    rows = [_result(row) for row in result.scalars().all()]
    return {
        "commitment_id": str(commitment_id),
        "category": commitment.category.value,
        "latest": rows[0] if rows else None,
        "history": rows,
    }
