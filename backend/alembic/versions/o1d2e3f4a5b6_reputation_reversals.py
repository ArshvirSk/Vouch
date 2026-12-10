"""add voided_by_moderation reason and event reversal reference

Revision ID: o1d2e3f4a5b6
Revises: n0c1d2e3f4a5
Create Date: 2026-12-09
"""

from typing import Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "o1d2e3f4a5b6"
down_revision: Union[str, None] = "n0c1d2e3f4a5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TYPE reputationreason ADD VALUE IF NOT EXISTS 'voided_by_moderation'"
    )
    op.add_column(
        "reputation_events",
        sa.Column("reverses_event_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_reputation_events_reverses_event",
        "reputation_events",
        "reputation_events",
        ["reverses_event_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_reputation_events_reverses_event",
        "reputation_events",
        type_="foreignkey",
    )
    op.drop_column("reputation_events", "reverses_event_id")
    # Postgres cannot remove an enum value; the label stays after downgrade.
