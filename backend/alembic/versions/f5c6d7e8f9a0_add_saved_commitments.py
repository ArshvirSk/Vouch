"""add saved commitments

Revision ID: f5c6d7e8f9a0
Revises: e4b5c6d7f8a9
Create Date: 2026-12-07

Saved commitments need durable per-user state; the Saved page previously
showed the global feed.
"""

from typing import Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "f5c6d7e8f9a0"
down_revision: Union[str, None] = "e4b5c6d7f8a9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "saved_commitments",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("commitment_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["commitment_id"], ["commitments.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "user_id", "commitment_id", name="uq_saved_commitments_user_commitment"
        ),
    )


def downgrade() -> None:
    op.drop_table("saved_commitments")
