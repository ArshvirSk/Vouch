import uuid
from datetime import datetime, timezone
from sqlalchemy import String, Numeric, text, DateTime
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base
from app.services.field_crypto import EncryptedString


class User(Base):
    """Users table — TRD §3."""

    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    handle: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    email: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    # Hybrid Auth Fields
    privy_id: Mapped[str | None] = mapped_column(String, unique=True, nullable=True)
    wallet_address: Mapped[str | None] = mapped_column(String, unique=True, nullable=True)
    auth_provider: Mapped[str] = mapped_column(String, default="email", server_default=text("'email'"))
    reputation_score: Mapped[float] = mapped_column(
        Numeric(5, 2), default=0, server_default=text("0")
    )
    created_at: Mapped[datetime] = mapped_column(
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        server_default=text("now()"),
    )
    current_streak: Mapped[int] = mapped_column(default=0, server_default=text("0"))
    longest_streak: Mapped[int] = mapped_column(default=0, server_default=text("0"))
    is_moderator: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
    # Moderation holds. Excluded accounts still cast votes, but cannot count
    # toward cross-cluster support; suspended accounts also cannot join or be
    # seated from a jury pool.
    bridging_excluded: Mapped[bool] = mapped_column(
        default=False, server_default=text("false")
    )
    is_suspended: Mapped[bool] = mapped_column(
        default=False, server_default=text("false")
    )
    # Set when the owner deletes the account. The row stays so public promises
    # and jury history keep their audit trail, but every identifier is gone.
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    # Phase 3: native on-chain reputation attestation state
    onchain_score: Mapped[float | None] = mapped_column(nullable=True)
    onchain_tx_hash: Mapped[str | None] = mapped_column(String, nullable=True)
    onchain_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # India PRD §5 — self-declared ward/constituency (civic vote eligibility)
    ward: Mapped[str | None] = mapped_column(String(200), nullable=True)

    # Notification preference and UI locale. Hindi/Marathi drafts need review.
    preferred_channel: Mapped[str] = mapped_column(
        String(20), default="email", server_default=text("'email'")
    )
    locale: Mapped[str] = mapped_column(
        String(5), default="en", server_default=text("'en'")
    )
    # E.164 number for WhatsApp delivery, e.g. +919876543210.
    phone_number: Mapped[str | None] = mapped_column(
        EncryptedString(255), nullable=True
    )
    # Explicit consent. No WhatsApp message may send without a recorded opt-in
    # that is newer than the last opt-out.
    whatsapp_opt_in_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    whatsapp_opt_out_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    # Relationships
    commitments = relationship(
        "Commitment",
        back_populates="author",
        foreign_keys="Commitment.author_id",
        lazy="selectin",
    )
    reputation_events = relationship("ReputationEvent", back_populates="user", lazy="selectin")
