import uuid
import enum
from datetime import datetime, timezone
from sqlalchemy import String, ForeignKey, Index, text, Enum, DateTime
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from app.database import Base


class JuryPool(Base):
    __tablename__ = "jury_pools"

    id: Mapped[uuid.UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    commitment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("commitments.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    staked_amount: Mapped[float] = mapped_column(default=0.0)
    # Reputation bond that was actually slashed at resolution (0 when released).
    stake_slashed: Mapped[float] = mapped_column(default=0.0, server_default=text("0"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=text("now()"),
    )

    user = relationship("User")
    commitment = relationship("Commitment")


class CommitmentStatus(str, enum.Enum):
    """commitment_status enum — TRD §3."""
    OPEN = "open"
    EVIDENCE_SUBMITTED = "evidence_submitted"
    IN_VERIFICATION = "in_verification"
    MET = "met"
    BROKEN = "broken"
    DISPUTED = "disputed"
    EXPIRED = "expired"
    # Appeal after a quorum collapse whose pool cannot seat a fresh jury yet.
    WAITING_FOR_JURORS = "waiting_for_jurors"


class CommitmentCategory(str, enum.Enum):
    """commitment_category enum — India PRD §3/§4.

    personal: existing personal accountability flow (unchanged)
    civic:    promises by public officials, verified by ward residents (PRD §5)
    vendor:   contractor/service promises, verified by the customer (PRD §6)
    """
    PERSONAL = "personal"
    CIVIC = "civic"
    VENDOR = "vendor"


class Commitment(Base):
    """Commitments table — TRD §3."""

    __tablename__ = "commitments"
    __table_args__ = (
        Index("ix_commitments_author_status", "author_id", "status"),
        Index("ix_commitments_accountable", "accountable_id"),
        Index("ix_commitments_deadline", "deadline"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    author_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id"), nullable=False
    )
    # The party who owns the promise. For personal/vendor commitments this
    # defaults to the author; for civic promises the author is the resident
    # who logged it, while the accountable party is the public figure.
    # Reputation accrues to this user, never to the submitter.
    accountable_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String, nullable=False)
    description: Mapped[str | None] = mapped_column(String, nullable=True)
    measurable_condition: Mapped[str] = mapped_column(String, nullable=False)
    deadline: Mapped[datetime] = mapped_column(nullable=False)
    status: Mapped[CommitmentStatus] = mapped_column(
        Enum(CommitmentStatus, values_callable=lambda obj: [e.value for e in obj]),
        default=CommitmentStatus.OPEN,
        server_default=text("'open'"),
    )
    # sha256(title+description+condition+deadline) — for future on-chain anchoring
    content_hash: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        server_default=text("now()"),
    )
    resolved_at: Mapped[datetime | None] = mapped_column(nullable=True)
    # Set when an appeal re-opens voting. Normal votes end at deadline +
    # vote_window; an appeal gets a fresh window without changing the
    # content-hashed original deadline.
    voting_ends_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    appeal_count: Mapped[int] = mapped_column(default=0, server_default=text("0"))
    appeal_reason: Mapped[str | None] = mapped_column(String, nullable=True)
    # One replacement invite is allowed per commitment after a decline.
    replacement_count: Mapped[int] = mapped_column(default=0, server_default=text("0"))
    # Set when a lost quorum already earned its one 72-hour extension.
    vote_window_extended: Mapped[bool] = mapped_column(
        default=False, server_default=text("false")
    )
    # When a quorum-lost appeal went into waiting_for_jurors. A moderator may
    # resolve it by hand seven days later.
    waiting_for_jurors_since: Mapped[datetime | None] = mapped_column(
        DateTime, nullable=True
    )
    onchain_tx_hash: Mapped[str | None] = mapped_column(String, nullable=True)
    is_public: Mapped[bool] = mapped_column(default=False, server_default="false")
    jury_pool_size: Mapped[int | None] = mapped_column(nullable=True)

    # India PRD §3/§4/§5 — category + civic metadata
    category: Mapped[CommitmentCategory] = mapped_column(
        Enum(CommitmentCategory, values_callable=lambda obj: [e.value for e in obj]),
        default=CommitmentCategory.PERSONAL,
        server_default=text("'personal'"),
        index=True,
    )
    official_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    official_role: Mapped[str | None] = mapped_column(String(200), nullable=True)
    ward: Mapped[str | None] = mapped_column(String(200), nullable=True, index=True)
    # 'crowd' | 'sourced' — always labeled per PRD §5
    source_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    source_citation: Mapped[str | None] = mapped_column(String, nullable=True)

    # Relationships
    author = relationship(
        "User", back_populates="commitments", foreign_keys=[author_id], lazy="selectin"
    )
    accountable = relationship(
        "User", foreign_keys=[accountable_id], lazy="selectin"
    )
    jurors = relationship("CommitmentJuror", back_populates="commitment", lazy="selectin")
    evidence = relationship("Evidence", back_populates="commitment", lazy="selectin")
    votes = relationship("Vote", back_populates="commitment", lazy="selectin")


class CommitmentJuror(Base):
    """Commitment jurors mapping — TRD §3."""

    __tablename__ = "commitment_jurors"
    __table_args__ = (
        Index("ix_commitment_jurors_unique", "commitment_id", "juror_id", unique=True),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    commitment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("commitments.id"), nullable=False
    )
    juror_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id"), nullable=False
    )
    invited_at: Mapped[datetime] = mapped_column(
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        server_default=text("now()"),
    )
    # pending | accepted | declined — only accepted jurors can vote.
    invite_status: Mapped[str] = mapped_column(
        String(20), default="pending", server_default=text("'pending'")
    )
    responded_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    # Relationships
    commitment = relationship("Commitment", back_populates="jurors")
    juror = relationship("User", lazy="selectin")
