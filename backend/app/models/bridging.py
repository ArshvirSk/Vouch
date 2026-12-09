"""Per-verdict cross-cluster bridging result."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, ForeignKey, Index, Integer, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class BridgingResult(Base):
    """Stored cluster breakdown for one civic resolution."""

    __tablename__ = "bridging_results"
    __table_args__ = (
        Index("ix_bridging_results_commitment_time", "commitment_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    commitment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("commitments.id", ondelete="CASCADE"), nullable=False
    )
    verdict: Mapped[str] = mapped_column(String(20), nullable=False)
    applied: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    cluster_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    winning_clusters: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    reason: Mapped[str | None] = mapped_column(String(100), nullable=True)
    # Anti-sybil flag: a supporting cluster pair shares a creation window.
    bridging_flagged: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    clusters: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        server_default=text("now()"),
    )
