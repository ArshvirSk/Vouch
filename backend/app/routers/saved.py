"""Saved commitments — per-user bookmarks for later review."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user
from app.database import get_db
from app.models.commitment import Commitment
from app.models.saved import SavedCommitment
from app.models.user import User
from app.routers.commitments import commitment_to_response
from app.schemas import CommitmentResponse

router = APIRouter(prefix="/saved", tags=["saved"])


@router.get("", response_model=list[CommitmentResponse])
async def list_saved(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(Commitment)
        .join(SavedCommitment, SavedCommitment.commitment_id == Commitment.id)
        .where(SavedCommitment.user_id == current_user.id)
        .order_by(SavedCommitment.created_at.desc())
    )
    return [commitment_to_response(c) for c in result.scalars().all()]


@router.get("/{commitment_id}", response_model=dict)
async def get_saved_status(
    commitment_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(SavedCommitment.id).where(
            SavedCommitment.user_id == current_user.id,
            SavedCommitment.commitment_id == commitment_id,
        )
    )
    return {"saved": result.scalar_one_or_none() is not None}


@router.post("/{commitment_id}", response_model=dict, status_code=status.HTTP_201_CREATED)
async def save_commitment(
    commitment_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    commitment = await db.get(Commitment, commitment_id)
    if not commitment:
        raise HTTPException(status_code=404, detail="Commitment not found")

    existing = await db.execute(
        select(SavedCommitment.id).where(
            SavedCommitment.user_id == current_user.id,
            SavedCommitment.commitment_id == commitment_id,
        )
    )
    if existing.scalar_one_or_none():
        return {"saved": True}

    db.add(SavedCommitment(user_id=current_user.id, commitment_id=commitment_id))
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
    return {"saved": True}


@router.delete("/{commitment_id}", response_model=dict)
async def unsave_commitment(
    commitment_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(SavedCommitment).where(
            SavedCommitment.user_id == current_user.id,
            SavedCommitment.commitment_id == commitment_id,
        )
    )
    row = result.scalar_one_or_none()
    if row:
        await db.delete(row)
        await db.commit()
    return {"saved": False}
