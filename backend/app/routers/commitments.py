"""Commitments router — TRD §4.1, §5.

POST /commitments          — create commitment
GET  /commitments/{id}     — detail
GET  /commitments          — list/filter
"""

import hashlib
import uuid
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select, func, or_, delete
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import get_settings
from app.database import get_db
from app.auth import get_current_user
from app.models.user import User
from app.models.commitment import (
    Commitment,
    CommitmentCategory,
    CommitmentJuror,
    CommitmentStatus,
    JuryPool,
)
from app.models.bridging import BridgingResult
from app.models.evidence import Evidence
from app.models.vote import Vote
from app.services.quorum import _draw_from_pool, eligible_pool_rows, quorum_target
from app.schemas import (
    CommitmentCreate,
    CommitmentUpdate,
    CommitmentResponse,
    CommitmentListResponse,
    UserPublic,
)
from app.services.falsifiability import check_falsifiability

router = APIRouter(prefix="/commitments", tags=["commitments"])


def compute_content_hash(title: str, description: str | None, condition: str, deadline: datetime) -> str:
    """sha256(title + description + condition + deadline) — TRD §3."""
    raw = f"{title}|{description or ''}|{condition}|{deadline.isoformat()}"
    return hashlib.sha256(raw.encode()).hexdigest()


def commitment_to_response(commitment: Commitment, *, author: User | None = None) -> CommitmentResponse:
    """Convert ORM model to response schema.

    `author` can be supplied when the relationship is not eagerly loaded
    (e.g. right after a create + refresh), avoiding an implicit lazy load in
    an async session.
    """
    resolved_author = author if author is not None else commitment.author
    return CommitmentResponse(
        id=commitment.id,
        author_id=commitment.author_id,
        accountable_id=commitment.accountable_id,
        title=commitment.title,
        description=commitment.description,
        measurable_condition=commitment.measurable_condition,
        deadline=commitment.deadline,
        status=commitment.status.value,
        content_hash=commitment.content_hash,
        created_at=commitment.created_at,
        resolved_at=commitment.resolved_at,
        voting_ends_at=commitment.voting_ends_at,
        appeal_count=commitment.appeal_count,
        appeal_reason=commitment.appeal_reason,
        is_public=commitment.is_public,
        jury_pool_size=commitment.jury_pool_size,
        author=UserPublic.model_validate(resolved_author) if resolved_author else None,
        juror_count=len(commitment.jurors) if commitment.jurors else 0,
        evidence_count=len(commitment.evidence) if commitment.evidence else 0,
        category=commitment.category.value,
        official_name=commitment.official_name,
        official_role=commitment.official_role,
        ward=commitment.ward,
        source_type=commitment.source_type,
        source_citation=commitment.source_citation,
        vote_count=len(commitment.votes) if commitment.votes else 0,
        voided_vote_count=(
            sum(1 for vote in commitment.votes if vote.voided_at is not None)
            if commitment.votes
            else 0
        ),
    )


@router.post("", response_model=CommitmentResponse, status_code=status.HTTP_201_CREATED)
async def create_commitment(
    req: CommitmentCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Create a new commitment — TRD §4.1.

    1. Calls falsifiability check on measurable_condition
    2. Validates juror handles (2-5, must exist, can't include author)
    3. Computes content_hash
    4. Inserts commitment + commitment_jurors rows
    """
    # Falsifiability check — TRD §4.1 step 2
    check = check_falsifiability(req.measurable_condition)
    if not check.is_falsifiable:
        detail = "Commitment condition is not falsifiable: " + check.reason
        if getattr(check, "suggested_rewrite", None):
            detail += f"\nSuggested rewrite: {check.suggested_rewrite}"
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=detail,
        )

    # Validate deadline is in the future
    if req.deadline <= datetime.now(timezone.utc):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Deadline must be in the future",
        )

    # Validate juror handles — must exist, can't include author.
    # Civic commitments use an open ward jury (PRD §5) — no named jurors.
    juror_users = []
    if not req.is_public and req.category != "civic":
        if not (2 <= len(req.juror_handles) <= 5):
            raise HTTPException(status_code=422, detail="Private commitments must have 2-5 jurors")
            
        for handle in req.juror_handles:
            if handle == current_user.handle:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="You cannot be your own juror",
                )
            result = await db.execute(select(User).where(User.handle == handle))
            juror = result.scalar_one_or_none()
            if not juror:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Juror with handle '{handle}' not found",
                )
            juror_users.append(juror)

    # Who owns this promise? Personal/vendor commitments belong to their
    # author. A civic promise is logged by a resident but belongs to the
    # public figure; link it when official_name matches a Vouch handle.
    accountable_id = current_user.id
    if req.category == "civic":
        accountable_id = None
        if req.official_name:
            subject_result = await db.execute(
                select(User).where(
                    func.lower(User.handle) == req.official_name.strip().lower()
                )
            )
            subject = subject_result.scalar_one_or_none()
            if subject:
                accountable_id = subject.id

    # Compute content hash — TRD §3
    content_hash = compute_content_hash(
        req.title, req.description, req.measurable_condition, req.deadline
    )

    # Public commitments always need a jury pool. Civic promises default to
    # the configured open-jury size so they can actually be seated.
    is_public = req.is_public or req.category == "civic"
    pool_size = req.jury_pool_size
    if is_public and pool_size is None:
        pool_size = get_settings().public_jury_pool_size

    # Create commitment
    commitment = Commitment(
        author_id=current_user.id,
        accountable_id=accountable_id,
        title=req.title,
        description=req.description,
        measurable_condition=req.measurable_condition,
        deadline=req.deadline.replace(tzinfo=None),
        content_hash=content_hash,
        is_public=is_public,
        jury_pool_size=pool_size,
        category=CommitmentCategory(req.category),
        official_name=req.official_name,
        official_role=req.official_role,
        ward=req.ward,
        source_type=req.source_type,
        source_citation=req.source_citation,
    )
    db.add(commitment)
    await db.flush()  # Get the ID

    # Create juror assignments
    for juror in juror_users:
        db.add(CommitmentJuror(
            commitment_id=commitment.id,
            juror_id=juror.id,
        ))
        
        # Create notification for juror
        from app.models.notification import Notification, NotificationType
        db.add(Notification(
            user_id=juror.id,
            type=NotificationType.INVITE,
            message=f"You have been invited to be a juror for '{req.title}' by @{current_user.handle}.",
            link=f"/commitment/{commitment.id}",
        ))

    await db.commit()
    await db.refresh(commitment)

    return commitment_to_response(commitment, author=current_user)


class AppealRequest(BaseModel):
    reason: str = Field(min_length=10, max_length=2000)


@router.post("/{commitment_id}/appeal", response_model=CommitmentResponse)
async def appeal_commitment(
    commitment_id: uuid.UUID,
    req: AppealRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Re-open a disputed verdict for one fresh jury vote.

    Limited to DISPUTED outcomes: they carry no reputation event, so a
    re-hearing cannot double-count reputation. The original deadline (and
    therefore the content hash) is left untouched.
    """
    commitment = await db.get(Commitment, commitment_id)
    if not commitment:
        raise HTTPException(status_code=404, detail="Commitment not found")

    if current_user.id not in (commitment.author_id, commitment.accountable_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the author or accountable party can appeal this verdict",
        )
    if commitment.status != CommitmentStatus.DISPUTED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only a disputed verdict can be appealed",
        )
    if commitment.appeal_count >= 1:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This verdict has already been appealed once",
        )

    failed_quorum = (await db.execute(
        select(BridgingResult)
        .where(
            BridgingResult.commitment_id == commitment.id,
            BridgingResult.reason == "quorum_lost",
        )
        .order_by(BridgingResult.created_at.desc())
        .limit(1)
    )).scalar_one_or_none()

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    waiting_for_jurors = False

    if failed_quorum is not None:
        # The old jury could not reach quorum, so it cannot hear the appeal.
        # Draw a fresh jury from the pool, never the lost seats.
        target = await quorum_target(db, commitment)
        seats = (await db.execute(
            select(CommitmentJuror).where(
                CommitmentJuror.commitment_id == commitment.id
            )
        )).scalars().all()
        eligible = await eligible_pool_rows(db, commitment)

        for seat in seats:
            seat.invite_status = "revoked"
        # Keep old ballots for the audit trail; they must not count.
        old_votes = (await db.execute(
            select(Vote).where(
                Vote.commitment_id == commitment.id,
                Vote.voided_at.is_(None),
            )
        )).scalars().all()
        for old_vote in old_votes:
            old_vote.voided_at = now
            old_vote.void_reason = "appeal_after_quorum_lost"
        await db.flush()

        if len(eligible) < target:
            # Nothing to seat yet. Wait for the pool to grow and let the
            # scheduler retry; a moderator may resolve it after seven days.
            waiting_for_jurors = True
            from app.models.notification import Notification, NotificationType
            db.add(Notification(
                user_id=commitment.author_id,
                type=NotificationType.VOTE_OPEN,
                message=(
                    f"The appeal for '{commitment.title}' is waiting for "
                    f"jurors: the pool needs {target} eligible members and "
                    f"has {len(eligible)}. New jurors are retried every "
                    "15 minutes."
                ),
                link=f"/commitment/{commitment.id}",
            ))
        else:
            await _draw_from_pool(db, commitment, target)
    else:
        juror_ids = list((await db.execute(
            select(CommitmentJuror.juror_id).where(
                CommitmentJuror.commitment_id == commitment.id
            )
        )).scalars().all())
        if not juror_ids:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="There are no seated jurors to hear an appeal",
            )

        # Clear the old ballots so the seated jurors can vote again.
        await db.execute(delete(Vote).where(Vote.commitment_id == commitment.id))

        from app.models.notification import Notification, NotificationType
        for juror_id in juror_ids:
            db.add(Notification(
                user_id=juror_id,
                type=NotificationType.VOTE_OPEN,
                message=(
                    f"A disputed verdict on '{commitment.title}' was appealed. "
                    "Re-vote within the new 72-hour window."
                ),
                link=f"/commitment/{commitment.id}",
            ))

    commitment.status = (
        CommitmentStatus.WAITING_FOR_JURORS
        if waiting_for_jurors
        else CommitmentStatus.IN_VERIFICATION
    )
    commitment.resolved_at = None
    commitment.waiting_for_jurors_since = now if waiting_for_jurors else None
    commitment.voting_ends_at = (
        None
        if waiting_for_jurors
        else now + timedelta(hours=get_settings().vote_window_hours)
    )
    commitment.appeal_count += 1
    commitment.appeal_reason = req.reason.strip()

    await db.commit()
    # Reload the selectin relationships before serializing; the seat and vote
    # rows changed in this request.
    await db.refresh(commitment)

    response = commitment_to_response(commitment)
    response.vote_count = 0
    return response


@router.patch("/{commitment_id}", response_model=CommitmentResponse)
async def update_commitment(
    commitment_id: uuid.UUID,
    req: CommitmentUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Edit an open commitment. Author only.

    Blocked once evidence exists, a ballot is cast, or the commitment is
    anchored, because the content hash would no longer describe what was
    verified.
    """
    loaded = await db.execute(
        select(Commitment)
        .where(Commitment.id == commitment_id)
        .options(
            selectinload(Commitment.author),
            selectinload(Commitment.jurors),
            selectinload(Commitment.evidence),
            selectinload(Commitment.votes),
        )
    )
    commitment = loaded.scalar_one_or_none()
    if not commitment:
        raise HTTPException(status_code=404, detail="Commitment not found")
    if commitment.author_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the author can edit this commitment",
        )
    if commitment.status != CommitmentStatus.OPEN:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only an open commitment can be edited",
        )
    if commitment.onchain_tx_hash is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An anchored commitment cannot be edited",
        )
    if commitment.evidence or commitment.votes:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A commitment with evidence or votes cannot be edited",
        )

    if req.title is not None:
        commitment.title = req.title.strip()
    if req.description is not None:
        commitment.description = req.description
    if req.measurable_condition is not None:
        check = check_falsifiability(req.measurable_condition)
        if not check.is_falsifiable:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Commitment condition is not falsifiable: " + check.reason,
            )
        commitment.measurable_condition = req.measurable_condition
    if req.deadline is not None:
        deadline = req.deadline
        if deadline.tzinfo is not None:
            deadline = deadline.astimezone(timezone.utc).replace(tzinfo=None)
        if deadline <= datetime.now(timezone.utc).replace(tzinfo=None):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Deadline must be in the future",
            )
        commitment.deadline = deadline

    commitment.content_hash = compute_content_hash(
        commitment.title,
        commitment.description,
        commitment.measurable_condition,
        commitment.deadline,
    )

    await db.commit()
    await db.refresh(commitment)
    return commitment_to_response(commitment, author=current_user)


@router.delete("/{commitment_id}", response_model=dict)
async def delete_commitment(
    commitment_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Delete an open commitment with no evidence and no votes. Author only.

    This removes the promise and its seats. Anything already judged or
    anchored must stay for the audit trail.
    """
    loaded = await db.execute(
        select(Commitment)
        .where(Commitment.id == commitment_id)
        .options(
            selectinload(Commitment.jurors),
            selectinload(Commitment.evidence),
            selectinload(Commitment.votes),
        )
    )
    commitment = loaded.scalar_one_or_none()
    if not commitment:
        raise HTTPException(status_code=404, detail="Commitment not found")
    if commitment.author_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the author can delete this commitment",
        )
    if commitment.status != CommitmentStatus.OPEN:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only an open commitment can be deleted",
        )
    if commitment.onchain_tx_hash is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An anchored commitment cannot be deleted",
        )
    if commitment.evidence or commitment.votes:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A commitment with evidence or votes cannot be deleted",
        )

    from app.models.milestone import Milestone
    from app.models.notification import Notification
    from app.models.saved import SavedCommitment

    milestones = (await db.execute(
        select(func.count()).select_from(Milestone).where(
            Milestone.commitment_id == commitment.id
        )
    )).scalar() or 0
    if milestones:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Remove the milestones before deleting this commitment",
        )

    # Rows without a database-level cascade must be removed first.
    await db.execute(delete(CommitmentJuror).where(CommitmentJuror.commitment_id == commitment.id))
    await db.execute(delete(JuryPool).where(JuryPool.commitment_id == commitment.id))
    await db.execute(delete(SavedCommitment).where(SavedCommitment.commitment_id == commitment.id))
    await db.execute(
        delete(Notification).where(Notification.link == f"/commitment/{commitment.id}")
    )
    await db.delete(commitment)
    await db.commit()
    return {"deleted": True, "id": str(commitment_id)}


@router.get("/{commitment_id}", response_model=CommitmentResponse)
async def get_commitment(
    commitment_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
):
    """Get commitment detail — public endpoint."""
    commitment = await db.get(Commitment, commitment_id)
    if not commitment:
        raise HTTPException(status_code=404, detail="Commitment not found")

    return commitment_to_response(commitment)


@router.get("", response_model=CommitmentListResponse)
async def list_commitments(
    author: str | None = Query(None, description="Filter by author handle"),
    status_filter: str | None = Query(None, alias="status", description="Filter by status"),
    category: str | None = Query(None, description="Filter by category: personal|civic|vendor"),
    ward: str | None = Query(None, description="Filter civic commitments by ward/constituency"),
    q: str | None = Query(None, description="Search title, description, condition, official or ward"),
    public_only: bool = Query(False, alias="public", description="Only public commitments"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    """List/filter commitments — public endpoint."""
    query = select(Commitment)

    if category:
        try:
            category_enum = CommitmentCategory(category)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid category: {category}")
        query = query.where(Commitment.category == category_enum)

    if ward:
        query = query.where(Commitment.category == CommitmentCategory.CIVIC)
        query = query.where(Commitment.ward == ward)

    if public_only:
        query = query.where(Commitment.is_public.is_(True))

    if q and q.strip():
        pattern = f"%{q.strip()}%"
        query = query.where(
            or_(
                Commitment.title.ilike(pattern),
                Commitment.description.ilike(pattern),
                Commitment.measurable_condition.ilike(pattern),
                Commitment.official_name.ilike(pattern),
                Commitment.ward.ilike(pattern),
            )
        )

    if author:
        # Look up author by handle
        author_result = await db.execute(select(User).where(User.handle == author))
        author_user = author_result.scalar_one_or_none()
        if author_user:
            query = query.where(Commitment.author_id == author_user.id)
        else:
            return CommitmentListResponse(commitments=[], total=0)

    if status_filter:
        try:
            status_enum = CommitmentStatus(status_filter)
            query = query.where(Commitment.status == status_enum)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid status: {status_filter}")

    # Count total
    count_query = select(func.count()).select_from(query.subquery())
    total_result = await db.execute(count_query)
    total = total_result.scalar() or 0

    # Fetch page
    query = query.order_by(Commitment.created_at.desc()).limit(limit).offset(offset)
    result = await db.execute(query)
    commitments = list(result.scalars().all())

    return CommitmentListResponse(
        commitments=[commitment_to_response(c) for c in commitments],
        total=total,
    )
