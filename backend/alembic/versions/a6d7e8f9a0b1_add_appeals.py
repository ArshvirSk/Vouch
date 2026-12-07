"""add appeals

Revision ID: a6d7e8f9a0b1
Revises: f5c6d7e8f9a0
Create Date: 2026-12-07

A disputed verdict can be appealed once by the author or accountable party.
The re-hearing needs its own voting window without mutating the original
deadline (which is part of the commitment's content hash).
"""

from typing import Union

from alembic import op
import sqlalchemy as sa

revision: str = "a6d7e8f9a0b1"
down_revision: Union[str, None] = "f5c6d7e8f9a0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "commitments", sa.Column("voting_ends_at", sa.DateTime(), nullable=True)
    )
    op.add_column(
        "commitments",
        sa.Column("appeal_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("commitments", "appeal_count")
    op.drop_column("commitments", "voting_ends_at")
