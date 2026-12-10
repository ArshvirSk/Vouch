"""add waiting_for_jurors status and its timestamp

Revision ID: q3f4a5b6c7d8
Revises: p2e3f4a5b6c7
Create Date: 2026-12-09
"""

from typing import Union

from alembic import op
import sqlalchemy as sa

revision: str = "q3f4a5b6c7d8"
down_revision: Union[str, None] = "p2e3f4a5b6c7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TYPE commitmentstatus ADD VALUE IF NOT EXISTS 'waiting_for_jurors'"
    )
    op.add_column(
        "commitments",
        sa.Column("waiting_for_jurors_since", sa.DateTime(), nullable=True),
    )


def downgrade() -> None:
    op.execute(
        "UPDATE commitments SET status = 'disputed' "
        "WHERE status = 'waiting_for_jurors'"
    )
    op.drop_column("commitments", "waiting_for_jurors_since")
    # Postgres cannot remove an enum value; the label stays after downgrade.
