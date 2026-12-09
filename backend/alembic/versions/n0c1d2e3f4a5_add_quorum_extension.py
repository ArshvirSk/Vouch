"""add quorum extension flag to commitments

Revision ID: n0c1d2e3f4a5
Revises: m9b0c1d2e3f4
Create Date: 2026-12-09
"""

from typing import Union

from alembic import op
import sqlalchemy as sa

revision: str = "n0c1d2e3f4a5"
down_revision: Union[str, None] = "m9b0c1d2e3f4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "commitments",
        sa.Column(
            "vote_window_extended",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )


def downgrade() -> None:
    op.drop_column("commitments", "vote_window_extended")
