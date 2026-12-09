"""Private jury invite acceptance and replacement."""

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user
from app.database import get_db
from app.models.commitment import (
    Commitment,
    CommitmentJuror,
    CommitmentStatus,
)
from app.models.notification import Notification, NotificationType
from app.models.user import User
from app.models.vote import Vote
from app.services.jury_resolution import resolve_commitment

router = APIRouter(prefix="/commitments", tags=["jury-invite"])

RESOLVED = {
    CommitmentStatus.MET,
    CommitmentStatus.BROKEN,
    CommitmentStatus.DISPUTED,
    CommitmentStatus.EXPIRED,
}


class InviteResponseRequest(BaseModel):
    decision: str = Field(..., pattern="^(accepted|declined)$")


class ReplacementInviteRequest(BaseModel):
    handle: str = Field(..., min_length=3, max_length=30)


async def _get_invite(db: AsyncSession, commitment_id: uuid.UUID, user_id: uuid.UUID) -> CommitmentJuror:
    result = await db.execute(
        select(CommitmentJuror).where(
            CommitmentJuror.commitment_id == commitment_id,
            CommitmentJuror.juror_id == user_id,
        )
    )
    invite = result.scalar_one_or_none()
    if invite is None:
        raise HTTPException(status_code=404, detail="You do not have an invite for this commitment")
    return invite


async def _resolve_if_quorum(db: AsyncSession, commitment: Commitment) -> None:
    """Resolve when every accepted juror has voted."""
    accepted = (await db.execute(
        select(func.count()).select_from(CommitmentJuror).where(
            CommitmentJuror.commitment_id == commitment.id,
            CommitmentJuror.invite_status == "accepted",
        )
    )).scalar() or 0
    votes = (await db.execute(
        select(func.count()).select_from(Vote).where(Vote.commitment_id == commitment.id)
    )).scalar() or 0
    if accepted > 0 and votes >= accepted:
        await resolve_commitment(db, commitment.id)


@router.get("/{commitment_id}/jury/invite")
async def get_invite(
    commitment_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return the signed-in user's invite status for this commitment."""
    commitment = await db.get(Commitment, commitment_id)
    if not commitment:
        raise HTTPException(status_code=404, detail="Commitment not found")
    invite = await _get_invite(db, commitment_id, current_user.id)
    return {
        "commitment_id": str(commitment_id),
        "invite_status": invite.invite_status,
        "can_vote": invite.invite_status == "accepted" and commitment.status == CommitmentStatus.IN_VERIFICATION,
    }


@router.post("/{commitment_id}/jury/respond")
async def respond_to_invite(
    commitment_id: uuid.UUID,
    req: InviteResponseRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Accept or decline a jury invite. Only accepted jurors can vote."""
    commitment = await db.get(Commitment, commitment_id)
    if not commitment:
        raise HTTPException(status_code=404, detail="Commitment not found")
    if commitment.status in RESOLVED:
        raise HTTPException(status_code=409, detail="This commitment is already resolved")

    invite = await _get_invite(db, commitment_id, current_user.id)
    if invite.invite_status == req.decision:
        return {"invite_status": invite.invite_status}
    if invite.invite_status != "pending":
        raise HTTPException(
            status_code=409,
            detail=f"You already responded to this invite ({invite.invite_status})",
        )

    invite.invite_status = req.decision
    invite.responded_at = datetime.now(timezone.utc).replace(tzinfo=None)
    await db.commit()

    if req.decision == "declined" and commitment.status == CommitmentStatus.IN_VERIFICATION:
        await _resolve_if_quorum(db, commitment)

    return {"invite_status": invite.invite_status}


@router.post("/{commitment_id}/jury/invite")
async def invite_replacement(
    commitment_id: uuid.UUID,
    req: ReplacementInviteRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Author invites a replacement after a juror declines."""
    commitment = await db.get(Commitment, commitment_id)
    if not commitment:
        raise HTTPException(status_code=404, detail="Commitment not found")
    if commitment.author_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the commitment author can invite a replacement")
    if commitment.status in RESOLVED:
        raise HTTPException(status_code=409, detail="This commitment is already resolved")
    if commitment.is_public:
        raise HTTPException(status_code=400, detail="Public juries are filled from the pool, not by manual invite")

    invites = list((await db.execute(
        select(CommitmentJuror).where(CommitmentJuror.commitment_id == commitment_id)
    )).scalars().all())
    if not any(i.invite_status == "declined" for i in invites):
        raise HTTPException(status_code=409, detail="There is no declined seat to fill")
    if len([i for i in invites if i.invite_status != "declined"]) >= 5:
        raise HTTPException(status_code=409, detail="This jury already has 5 active jurors")

    result = await db.execute(select(User).where(User.handle == req.handle))
    replacement = result.scalar_one_or_none()
    if replacement is None:
        raise HTTPException(status_code=404, detail=f"User '@{req.handle}' not found")
    if replacement.id == current_user.id:
        raise HTTPException(status_code=422, detail="You cannot invite yourself")
    if any(i.juror_id == replacement.id for i in invites):
        raise HTTPException(status_code=409, detail="This user already has an invite")

    db.add(CommitmentJuror(
        commitment_id=commitment_id,
        juror_id=replacement.id,
        invite_status="pending",
    ))
    db.add(Notification(
        user_id=replacement.id,
        type=NotificationType.INVITE,
        message=f"You have been invited to be a juror for '{commitment.title}' by @{current_user.handle}.",
        link=f"/commitment/{commitment_id}",
    ))
    await db.commit()
    return {"status": "invited", "handle": replacement.handle}
