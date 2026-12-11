"""Users router — TRD §5.

GET /users/{handle}                   — public profile + reputation
GET /users/{handle}/reputation-history — reputation events list
"""

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import select, func, or_, case, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.auth import get_current_user
from app.models.user import User
from app.models.commitment import (
    Commitment,
    CommitmentStatus,
    CommitmentJuror,
    JuryPool,
)
from app.models.evidence import Evidence
from app.models.vote import Vote, VoteChoice
from app.models.reputation import ReputationEvent
from app.models.saved import SavedCommitment
from app.models.notification import Notification
from app.schemas import UserPublic, ReputationEventResponse, ReputationHistoryResponse

router = APIRouter(prefix="/users", tags=["users"])


class WhatsAppOptInRequest(BaseModel):
    phone_number: str | None = Field(
        default=None, pattern=r"^\+[1-9]\d{7,14}$"
    )


class UserUpdate(BaseModel):
    """Fields a user may change about their own profile."""

    ward: str | None = Field(default=None, max_length=120)
    preferred_channel: str | None = Field(default=None, pattern="^(email|whatsapp|webhook)$")
    locale: str | None = Field(default=None, pattern="^(en|hi|mr)$")
    phone_number: str | None = Field(default=None, max_length=20)


@router.get("/me", response_model=UserPublic)
async def get_me(current_user: User = Depends(get_current_user)):
    """The signed-in user's own profile."""
    return UserPublic.model_validate(current_user)


@router.patch("/me", response_model=UserPublic)
async def update_me(
    payload: UserUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Update the signed-in user's profile.

    Ward is required before joining a ward-bound civic jury, so this is the
    self-service way to set it without an admin edit.
    """
    if payload.ward is not None:
        cleaned = payload.ward.strip()
        current_user.ward = cleaned or None
    if payload.preferred_channel is not None:
        current_user.preferred_channel = payload.preferred_channel
    if payload.locale is not None:
        current_user.locale = payload.locale
    if payload.phone_number is not None:
        cleaned = payload.phone_number.strip()
        current_user.phone_number = cleaned or None
    await db.commit()
    await db.refresh(current_user)
    return UserPublic.model_validate(current_user)


@router.post("/me/whatsapp/opt-in", response_model=UserPublic)
async def whatsapp_opt_in(
    payload: WhatsAppOptInRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Record explicit WhatsApp consent.

    A phone number is required, either in this request or already on the
    profile. The timestamp is kept even after an opt-out so the two events
    can be compared.
    """
    if payload.phone_number:
        current_user.phone_number = payload.phone_number
    if not current_user.phone_number:
        raise HTTPException(
            status_code=422,
            detail="Add a phone number before opting in to WhatsApp",
        )
    current_user.whatsapp_opt_in_at = datetime.now(timezone.utc).replace(tzinfo=None)
    await db.commit()
    await db.refresh(current_user)
    return UserPublic.model_validate(current_user)


@router.post("/me/whatsapp/opt-out", response_model=UserPublic)
async def whatsapp_opt_out(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Withdraw WhatsApp consent. No further WhatsApp messages are sent."""
    current_user.whatsapp_opt_out_at = datetime.now(timezone.utc).replace(tzinfo=None)
    await db.commit()
    await db.refresh(current_user)
    return UserPublic.model_validate(current_user)


@router.delete("/me", status_code=204)
async def delete_me(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Delete the signed-in account and erase its identifiers.

    Public promises, evidence and votes stay for the audit trail, but the
    account keeps no handle, email, phone, wallet or login identity. Live
    jury seats are revoked and their open ballots voided before the account
    is anonymised, so a deletion cannot silently remove a juror from a
    running vote.
    """
    if current_user.deleted_at is not None:
        return Response(status_code=204)

    from app.routers.admin import _void_open_ballots
    from app.services.quorum import ensure_quorum

    voided, affected = await _void_open_ballots(
        db,
        {current_user.id},
        moderator_id=current_user.id,
        reason="account_deleted",
    )
    for commitment_id in affected:
        commitment = await db.get(Commitment, commitment_id)
        if commitment is not None:
            await ensure_quorum(db, commitment)

    await db.execute(delete(SavedCommitment).where(SavedCommitment.user_id == current_user.id))
    await db.execute(delete(Notification).where(Notification.user_id == current_user.id))
    await db.execute(delete(JuryPool).where(JuryPool.user_id == current_user.id))

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    current_user.handle = f"deleted_{current_user.id.hex[:12]}"
    current_user.email = f"deleted+{current_user.id}@deleted.invalid"
    current_user.privy_id = None
    current_user.wallet_address = None
    current_user.phone_number = None
    current_user.whatsapp_opt_in_at = None
    current_user.whatsapp_opt_out_at = None
    current_user.is_suspended = True
    current_user.deleted_at = now
    await db.commit()
    return Response(status_code=204)


@router.get("/me/export")
async def export_me(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Download everything the signed-in user has stored, as JSON."""
    commitments = (await db.execute(
        select(Commitment)
        .where(or_(
            Commitment.author_id == current_user.id,
            Commitment.accountable_id == current_user.id,
        ))
        .order_by(Commitment.created_at.desc())
    )).scalars().all()
    votes = (await db.execute(
        select(Vote).where(Vote.juror_id == current_user.id).order_by(Vote.voted_at.desc())
    )).scalars().all()
    evidence = (await db.execute(
        select(Evidence)
        .where(Evidence.submitter_id == current_user.id)
        .order_by(Evidence.submitted_at.desc())
    )).scalars().all()
    reputation = (await db.execute(
        select(ReputationEvent)
        .where(ReputationEvent.user_id == current_user.id)
        .order_by(ReputationEvent.created_at.desc())
    )).scalars().all()
    saved = (await db.execute(
        select(SavedCommitment.commitment_id).where(
            SavedCommitment.user_id == current_user.id
        )
    )).scalars().all()

    payload = {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "user": {
            "id": str(current_user.id),
            "handle": current_user.handle,
            "email": current_user.email,
            "phone_number": current_user.phone_number,
            "ward": current_user.ward,
            "locale": current_user.locale,
            "preferred_channel": current_user.preferred_channel,
            "wallet_address": current_user.wallet_address,
            "reputation_score": float(current_user.reputation_score),
            "created_at": current_user.created_at.isoformat(),
        },
        "commitments": [
            {
                "id": str(c.id),
                "title": c.title,
                "description": c.description,
                "measurable_condition": c.measurable_condition,
                "deadline": c.deadline.isoformat(),
                "status": getattr(c.status, "value", c.status),
                "category": getattr(c.category, "value", c.category),
                "created_at": c.created_at.isoformat(),
            }
            for c in commitments
        ],
        "votes": [
            {
                "id": str(v.id),
                "commitment_id": str(v.commitment_id),
                "vote": getattr(v.vote, "value", v.vote),
                "reason": v.reason,
                "voted_at": v.voted_at.isoformat(),
            }
            for v in votes
        ],
        "evidence": [
            {
                "id": str(e.id),
                "commitment_id": str(e.commitment_id),
                "type": getattr(e.type, "value", e.type),
                "content": e.content,
                "submitted_at": e.submitted_at.isoformat(),
            }
            for e in evidence
        ],
        "reputation_events": [
            {
                "id": str(r.id),
                "delta": float(r.delta),
                "reason": r.reason.value,
                "commitment_id": str(r.commitment_id) if r.commitment_id else None,
                "created_at": r.created_at.isoformat(),
            }
            for r in reputation
        ],
        "saved_commitment_ids": [str(item) for item in saved],
    }
    return JSONResponse(
        content=payload,
        headers={"Content-Disposition": 'attachment; filename="vouch-export.json"'},
    )


@router.get("/search", response_model=list[dict])
async def search_users(
    q: str,
    db: AsyncSession = Depends(get_db),
):
    """Search users by handle prefix."""
    if not q or len(q) < 2:
        return []
    
    result = await db.execute(
        select(User)
        .where(User.handle.ilike(f"%{q}%"), User.deleted_at.is_(None))
        .limit(5)
    )
    users = result.scalars().all()
    return [{"handle": u.handle, "id": str(u.id)} for u in users]


@router.get("/{handle}/partners", response_model=list[dict])
async def get_user_partners(
    handle: str,
    limit: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    """People who served as jurors on this user's commitments."""
    result = await db.execute(select(User).where(User.handle == handle))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    partner = User.__table__.alias("partner")
    rows = await db.execute(
        select(
            partner.c.id,
            partner.c.handle,
            partner.c.reputation_score,
            func.count(Commitment.id).label("shared_commitments"),
            func.count(case((Commitment.status == CommitmentStatus.MET, 1))).label("kept"),
            func.count(case((Commitment.status == CommitmentStatus.BROKEN, 1))).label("broken"),
            func.max(Commitment.created_at).label("last_shared_at"),
        )
        .select_from(CommitmentJuror)
        .join(Commitment, Commitment.id == CommitmentJuror.commitment_id)
        .join(partner, partner.c.id == CommitmentJuror.juror_id)
        .where(
            or_(
                Commitment.author_id == user.id,
                Commitment.accountable_id == user.id,
            ),
            partner.c.id != user.id,
        )
        .group_by(partner.c.id, partner.c.handle, partner.c.reputation_score)
        .order_by(func.count(Commitment.id).desc(), partner.c.handle.asc())
        .limit(limit)
    )
    return [
        {
            "user_id": str(row.id),
            "handle": row.handle,
            "reputation_score": float(row.reputation_score or 0),
            "shared_commitments": row.shared_commitments,
            "kept_count": row.kept,
            "broken_count": row.broken,
            "last_shared_at": row.last_shared_at.isoformat() if row.last_shared_at else None,
        }
        for row in rows.all()
    ]


@router.get("/{handle}", response_model=dict)
async def get_user_profile(
    handle: str,
    db: AsyncSession = Depends(get_db),
):
    """Public profile — user info, commitment stats, jury stats."""
    result = await db.execute(select(User).where(User.handle == handle))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    # Commitment stats
    commitments_total = await db.execute(
        select(func.count())
        .select_from(Commitment)
        .where(or_(Commitment.author_id == user.id, Commitment.accountable_id == user.id))
        .where(Commitment.status.in_([
            CommitmentStatus.MET,
            CommitmentStatus.BROKEN,
            CommitmentStatus.EXPIRED,
        ]))
    )
    total = commitments_total.scalar() or 0

    commitments_met = await db.execute(
        select(func.count())
        .select_from(Commitment)
        .where(
            or_(Commitment.author_id == user.id, Commitment.accountable_id == user.id),
            Commitment.status == CommitmentStatus.MET,
        )
    )
    met = commitments_met.scalar() or 0

    # Jury accuracy
    total_votes_result = await db.execute(
        select(func.count()).select_from(Vote).where(Vote.juror_id == user.id)
    )
    total_votes = total_votes_result.scalar() or 0

    accurate_events = await db.execute(
        select(func.count())
        .select_from(ReputationEvent)
        .where(
            ReputationEvent.user_id == user.id,
            ReputationEvent.reason == "jury_accurate",
        )
    )
    accurate = accurate_events.scalar() or 0

    jury_accuracy = (accurate / total_votes * 100) if total_votes > 0 else 0

    # Partners (users they've shared commitments with as jurors)
    partners_result = await db.execute(
        select(func.count(func.distinct(CommitmentJuror.juror_id)))
        .select_from(CommitmentJuror)
        .join(Commitment, Commitment.id == CommitmentJuror.commitment_id)
        .where(Commitment.author_id == user.id)
    )
    partner_count = partners_result.scalar() or 0

    # India PRD — "Your Impact" stats (distinct definitions):
    # contributions = evidence this user has submitted, across all
    # commitments (not just their own) — PRD §7 evidence flow
    contributions_result = await db.execute(
        select(func.count()).select_from(Evidence).where(
            Evidence.submitter_id == user.id
        )
    )
    contributions = contributions_result.scalar() or 0

    # promises_tracked = commitments this user has authored, any status —
    # everything they've put on the record
    promises_tracked_result = await db.execute(
        select(func.count()).select_from(Commitment).where(
            or_(Commitment.author_id == user.id, Commitment.accountable_id == user.id)
        )
    )
    promises_tracked = promises_tracked_result.scalar() or 0

    return {
        "user": UserPublic.model_validate(user).model_dump(),
        "stats": {
            "commitments_total": total,
            "commitments_met": met,
            "completion_rate": round((met / total * 100) if total > 0 else 0, 1),
            "jury_accuracy": round(jury_accuracy, 1),
            "total_votes_cast": total_votes,
            "partner_count": partner_count,
            "evidence_submitted": contributions,
            "commitments_authored": promises_tracked,
        },
    }


@router.get("/{handle}/reputation-history", response_model=ReputationHistoryResponse)
async def get_reputation_history(
    handle: str,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    """Reputation event history for a user."""
    result = await db.execute(select(User).where(User.handle == handle))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    events_result = await db.execute(
        select(ReputationEvent)
        .where(ReputationEvent.user_id == user.id)
        .order_by(ReputationEvent.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    events = list(events_result.scalars().all())

    return ReputationHistoryResponse(
        events=[
            ReputationEventResponse(
                id=e.id,
                user_id=e.user_id,
                delta=float(e.delta),
                reason=e.reason.value,
                commitment_id=e.commitment_id,
                created_at=e.created_at,
            )
            for e in events
        ],
        current_score=float(user.reputation_score),
    )


@router.get("/{handle}/activity", response_model=dict)
async def get_user_activity(
    handle: str,
    db: AsyncSession = Depends(get_db),
):
    """A user's public activity: resolved votes, evidence, reputation events.

    Only votes on resolved commitments are exposed so an in-progress jury is
    not influenced by seeing how others voted.
    """
    result = await db.execute(select(User).where(User.handle == handle))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    votes_result = await db.execute(
        select(Vote, Commitment)
        .join(Commitment, Commitment.id == Vote.commitment_id)
        .where(
            Vote.juror_id == user.id,
            Commitment.status.in_([
                CommitmentStatus.MET,
                CommitmentStatus.BROKEN,
                CommitmentStatus.DISPUTED,
            ]),
        )
        .order_by(Vote.voted_at.desc())
        .limit(50)
    )
    votes = [
        {
            "id": str(v.id),
            "commitment_id": str(v.commitment_id),
            "commitment_title": c.title,
            "vote": v.vote.value,
            "reason": v.reason,
            "voted_at": v.voted_at.isoformat(),
        }
        for v, c in votes_result.all()
    ]

    evidence_result = await db.execute(
        select(Evidence, Commitment)
        .join(Commitment, Commitment.id == Evidence.commitment_id)
        .where(Evidence.submitter_id == user.id)
        .order_by(Evidence.submitted_at.desc())
        .limit(50)
    )
    evidence = [
        {
            "id": str(e.id),
            "commitment_id": str(e.commitment_id),
            "commitment_title": c.title,
            "type": e.type.value,
            "content": e.content,
            "submitted_at": e.submitted_at.isoformat(),
        }
        for e, c in evidence_result.all()
    ]

    events_result = await db.execute(
        select(ReputationEvent)
        .where(ReputationEvent.user_id == user.id)
        .order_by(ReputationEvent.created_at.desc())
        .limit(50)
    )
    reputation = [
        {
            "id": str(e.id),
            "delta": float(e.delta),
            "reason": e.reason.value,
            "commitment_id": str(e.commitment_id) if e.commitment_id else None,
            "created_at": e.created_at.isoformat(),
        }
        for e in events_result.scalars().all()
    ]

    return {"votes": votes, "evidence": evidence, "reputation": reputation}


@router.get("/{handle}/commitments", response_model=list[dict])
async def get_user_commitments(
    handle: str,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    """Get all commitments authored by a user."""
    # Find user
    result = await db.execute(select(User).where(User.handle == handle))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    # Fetch commitments
    from app.schemas import CommitmentResponse
    commits_result = await db.execute(
        select(Commitment)
        .where(or_(Commitment.author_id == user.id, Commitment.accountable_id == user.id))
        .order_by(Commitment.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    commits = commits_result.scalars().all()
    
    return [CommitmentResponse.model_validate(c).model_dump() for c in commits]
