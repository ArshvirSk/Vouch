"""add anchor batches

Revision ID: d9e0f1a2b3c4
Revises: c8f9a0b1c2d3
Create Date: 2026-12-08
"""

from typing import Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "d9e0f1a2b3c4"
down_revision: Union[str, None] = "c8f9a0b1c2d3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "anchor_batches",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("root", sa.String(64), nullable=False),
        sa.Column("tx_hash", sa.String(100), nullable=False),
        sa.Column("leaves", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "anchored_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("root"),
        sa.UniqueConstraint("tx_hash"),
    )


def downgrade() -> None:
    op.drop_table("anchor_batches")
