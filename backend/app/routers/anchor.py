"""On-chain anchoring proofs for commitments."""

import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.anchor import AnchorBatch
from app.models.commitment import Commitment
from app.tasks.anchor import build_merkle_proof

router = APIRouter(prefix="/commitments", tags=["anchor"])


@router.get("/{commitment_id}/anchor-proof", response_model=dict)
async def get_anchor_proof(
    commitment_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
):
    """Merkle inclusion proof for a commitment's content hash.

    Returns the leaf, sibling path, batch root and anchoring transaction so a
    client can call VouchReputation.verifyInclusion.
    """
    commitment = await db.get(Commitment, commitment_id)
    if not commitment:
        raise HTTPException(status_code=404, detail="Commitment not found")
    if not commitment.onchain_tx_hash:
        raise HTTPException(
            status_code=404,
            detail="This commitment has not been anchored yet",
        )

    result = await db.execute(
        select(AnchorBatch).where(AnchorBatch.tx_hash == commitment.onchain_tx_hash)
    )
    batch = result.scalar_one_or_none()
    if not batch:
        raise HTTPException(
            status_code=404,
            detail="Proof data for this anchored batch is not stored",
        )

    index = next(
        (
            i
            for i, leaf in enumerate(batch.leaves)
            if leaf.get("commitment_id") == str(commitment.id)
        ),
        None,
    )
    if index is None:
        raise HTTPException(status_code=404, detail="Commitment leaf not found in batch")

    leaves = [leaf["content_hash"] for leaf in batch.leaves]
    return {
        "commitment_id": str(commitment.id),
        "content_hash": commitment.content_hash,
        "root": batch.root,
        "tx_hash": batch.tx_hash,
        "leaf_index": index,
        "proof": build_merkle_proof(leaves, index),
    }
