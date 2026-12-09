"""add moderation void columns to votes

Revision ID: m9b0c1d2e3f4
Revises: l8a9b0c1d2e3
Create Date: 2026-12-09
"""

from typing import Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "m9b0c1d2e3f4"
down_revision: Union[str, None] = "l8a9b0c1d2e3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("votes", sa.Column("voided_at", sa.DateTime(), nullable=True))
    op.add_column(
        "votes",
        sa.Column("voided_by", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "votes", sa.Column("void_reason", sa.String(length=200), nullable=True)
    )
    op.create_foreign_key(
        "fk_votes_voided_by_users",
        "votes",
        "users",
        ["voided_by"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("fk_votes_voided_by_users", "votes", type_="foreignkey")
    op.drop_column("votes", "void_reason")
    op.drop_column("votes", "voided_by")
    op.drop_column("votes", "voided_at")
