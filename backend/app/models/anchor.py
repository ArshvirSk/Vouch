import uuid
from datetime import datetime, timezone

from sqlalchemy import String, text, DateTime
from sqlalchemy.dialects.postgresql import JSONB, UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class AnchorBatch(Base):
    """A Merkle batch anchored on-chain, with the leaves needed for proofs."""

    __tablename__ = "anchor_batches"

    id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    root: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    tx_hash: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    # list[{"commitment_id": str, "content_hash": str}]
    leaves: Mapped[list] = mapped_column(JSONB, nullable=False)
    anchored_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        server_default=text("now()"),
    )
