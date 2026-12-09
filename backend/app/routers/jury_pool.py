"""Jury Pool router — Phase 5.

POST /commitments/{id}/jury-pool   — join the jury pool for a public commitment
GET  /commitments/{id}/jury-pool   — get pool info (size, user membership)
"""

import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel, Field

from app.database import get_db
from app.auth import get_current_user, get_optional_user
from app.models.user import User
from app.models.commitment import (
    Commitment,
    CommitmentCategory,
    CommitmentStatus,
    JuryPool,
)

router = APIRouter(prefix="/commitments", tags=["jury-pool"])


class JuryPoolResponse(BaseModel):
    pool_size: int
    target_size: int | None
    user_has_joined: bool
    user_staked_amount: float = 0.0
    available_stake: float | None = None
    eligible: bool = True
    reason: str | None = None


class JuryPoolJoinRequest(BaseModel):
    """Optional reputation bond reserved for the duration of the pool."""

    stake_amount: float = Field(0.0, ge=0, le=100)


def _ward_mismatch(commitment: Commitment, user: User) -> str | None:
    """Civic juries are limited to residents of the promise's ward."""
    if commitment.category != CommitmentCategory.CIVIC or not commitment.ward:
        return None
    if not user.ward:
        return "Set your ward on your profile before joining a civic jury."
    if user.ward.strip().lower() != commitment.ward.strip().lower():
        return f"This jury is limited to residents of {commitment.ward}."
    return None


class JuryPoolJoinResponse(BaseModel):
    status: str
    pool_size: int
    staked_amount: float = 0.0


@router.get("/{commitment_id}/jury-pool", response_model=JuryPoolResponse)
async def get_jury_pool(
    commitment_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User | None = Depends(get_optional_user),
):
    """Get jury pool info for a public commitment."""
    commitment = await db.get(Commitment, commitment_id)
    if not commitment:
        raise HTTPException(status_code=404, detail="Commitment not found")
    if not commitment.is_public:
        raise HTTPException(status_code=400, detail="This commitment does not have a public jury pool")

    # Count pool members
    count_result = await db.execute(
        select(func.count()).select_from(JuryPool).where(JuryPool.commitment_id == commitment_id)
    )
    pool_size = count_result.scalar() or 0

    joined = False
    user_staked = 0.0
    available_stake = None
    reason = None
    if current_user is not None:
        membership = await db.execute(
            select(JuryPool.staked_amount).where(
                JuryPool.commitment_id == commitment_id,
                JuryPool.user_id == current_user.id,
            )
        )
        staked_row = membership.scalar_one_or_none()
        joined = staked_row is not None
        user_staked = float(staked_row or 0)
        reason = _ward_mismatch(commitment, current_user)
        if current_user.is_suspended:
            reason = "This account is suspended from jury pools."

        reserved_result = await db.execute(
            select(func.coalesce(func.sum(JuryPool.staked_amount), 0))
            .join(Commitment, Commitment.id == JuryPool.commitment_id)
            .where(
                JuryPool.user_id == current_user.id,
                Commitment.status.in_([
                    CommitmentStatus.OPEN,
                    CommitmentStatus.EVIDENCE_SUBMITTED,
                    CommitmentStatus.IN_VERIFICATION,
                ]),
            )
        )
        reserved = float(reserved_result.scalar() or 0)
        available_stake = round(
            max(0.0, float(current_user.reputation_score or 0) - reserved), 2
        )

    return JuryPoolResponse(
        pool_size=pool_size,
        target_size=commitment.jury_pool_size,
        user_has_joined=joined,
        user_staked_amount=user_staked,
        available_stake=available_stake,
        eligible=reason is None,
        reason=reason,
    )


@router.post("/{commitment_id}/jury-pool", response_model=JuryPoolJoinResponse, status_code=status.HTTP_201_CREATED)
async def join_jury_pool(
    commitment_id: uuid.UUID,
    req: JuryPoolJoinRequest | None = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Join the jury pool for a public commitment."""
    commitment = await db.get(Commitment, commitment_id)
    if not commitment:
        raise HTTPException(status_code=404, detail="Commitment not found")
    if not commitment.is_public:
        raise HTTPException(status_code=400, detail="This commitment does not have a public jury pool")

    if current_user.is_suspended:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account is suspended from jury pools.",
        )

    # Can't join your own jury pool (as submitter or accountable party)
    if commitment.author_id == current_user.id or commitment.accountable_id == current_user.id:
        raise HTTPException(status_code=400, detail="You cannot join the jury pool for your own commitment")

    mismatch = _ward_mismatch(commitment, current_user)
    if mismatch:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=mismatch)

    # Check if already joined
    existing = await db.execute(
        select(JuryPool).where(
            JuryPool.commitment_id == commitment_id,
            JuryPool.user_id == current_user.id,
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="You have already joined this jury pool")

    stake = float(req.stake_amount) if req else 0.0
    if stake > 0:
        reserved_result = await db.execute(
            select(func.coalesce(func.sum(JuryPool.staked_amount), 0))
            .join(Commitment, Commitment.id == JuryPool.commitment_id)
            .where(
                JuryPool.user_id == current_user.id,
                Commitment.status.in_([
                    CommitmentStatus.OPEN,
                    CommitmentStatus.EVIDENCE_SUBMITTED,
                    CommitmentStatus.IN_VERIFICATION,
                ]),
            )
        )
        reserved = float(reserved_result.scalar() or 0)
        available = float(current_user.reputation_score or 0) - reserved
        if stake > available:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    f"Stake {stake:g} exceeds available reputation "
                    f"({max(0.0, available):.2f})."
                ),
            )

    pool_entry = JuryPool(
        commitment_id=commitment_id,
        user_id=current_user.id,
        staked_amount=stake,
    )
    db.add(pool_entry)
    await db.commit()

    # Get updated count
    count_result = await db.execute(
        select(func.count()).select_from(JuryPool).where(JuryPool.commitment_id == commitment_id)
    )
    pool_size = count_result.scalar() or 0

    return JuryPoolJoinResponse(
        status="joined", pool_size=pool_size, staked_amount=stake
    )
