from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel, Field
import uuid

from app.database import get_db
from app.auth import get_current_user, require_moderator
from app.models.user import User
from app.models.report import Report
from app.models.commitment import Commitment
from app.models.bridging import BridgingResult

router = APIRouter(prefix="/reports", tags=["reports"])

class ReportCreate(BaseModel):
    commitment_id: uuid.UUID
    reason: str = Field(min_length=3, max_length=500)


class ReportDecision(BaseModel):
    decision: str = Field(pattern="^(reviewed|dismissed|action_taken)$")

@router.post("", status_code=status.HTTP_201_CREATED)
async def create_report(
    req: ReportCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Submit a report for moderation (spam/abuse) on a public commitment."""
    commitment = await db.get(Commitment, req.commitment_id)
    if not commitment:
        raise HTTPException(status_code=404, detail="Commitment not found")
        
    report = Report(
        reporter_id=current_user.id,
        commitment_id=req.commitment_id,
        reason=req.reason
    )
    db.add(report)
    await db.commit()
    
    return {"status": "success", "message": "Report submitted"}


@router.get("", response_model=list[dict])
async def list_reports(
    status_filter: str | None = Query(None, alias="status"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_moderator),
):
    """Moderation queue for user reports."""
    query = (
        select(Report, Commitment, User)
        .join(Commitment, Commitment.id == Report.commitment_id)
        .outerjoin(User, User.id == Report.reporter_id)
    )
    if status_filter:
        query = query.where(Report.status == status_filter)

    result = await db.execute(query.order_by(Report.created_at.desc()).limit(200))
    items = [
        {
            "id": str(report.id),
            "kind": report.kind or "user",
            "reason": report.reason,
            "status": report.status,
            "created_at": report.created_at.isoformat(),
            "reporter_handle": reporter.handle if reporter else "system",
            "commitment_id": str(commitment.id),
            "commitment_title": commitment.title,
        }
        for report, commitment, reporter in result.all()
    ]

    # Anti-sybil flags are system entries in the same queue. They have no user
    # reporter and stay pending until a moderator reviews the verdict.
    flagged = await db.execute(
        select(BridgingResult, Commitment)
        .join(Commitment, Commitment.id == BridgingResult.commitment_id)
        .where(BridgingResult.bridging_flagged.is_(True))
        .order_by(BridgingResult.created_at.desc())
        .limit(200)
    )
    items.extend(
        {
            "id": f"bridging-{row.id}",
            "kind": "bridging",
            "reason": (
                "Bridging cluster pair flagged: most members were created in "
                "the same 7-day window. Verdict is under review."
            ),
            "status": "pending",
            "created_at": row.created_at.isoformat(),
            "reporter_handle": "system",
            "commitment_id": str(commitment.id),
            "commitment_title": commitment.title,
        }
        for row, commitment in flagged.all()
    )
    return items


@router.post("/{report_id}/resolve", response_model=dict)
async def resolve_report(
    report_id: uuid.UUID,
    req: ReportDecision,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_moderator),
):
    """Record a moderator decision on a report."""
    report = await db.get(Report, report_id)
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    report.status = req.decision
    await db.commit()
    return {"id": str(report.id), "status": report.status}
