"""add appeal reason

Revision ID: b7e8f9a0b1c2
Revises: a6d7e8f9a0b1
Create Date: 2026-12-07
"""

from typing import Union

from alembic import op
import sqlalchemy as sa

revision: str = "b7e8f9a0b1c2"
down_revision: Union[str, None] = "a6d7e8f9a0b1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("commitments", sa.Column("appeal_reason", sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column("commitments", "appeal_reason")
