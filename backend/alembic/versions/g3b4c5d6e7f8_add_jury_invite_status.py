"""add jury invite status and notification links

Revision ID: g3b4c5d6e7f8
Revises: f2a3b4c5d6e7
Create Date: 2026-12-09
"""

from typing import Union

from alembic import op
import sqlalchemy as sa

revision: str = "g3b4c5d6e7f8"
down_revision: Union[str, None] = "f2a3b4c5d6e7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "commitment_jurors",
        sa.Column(
            "invite_status",
            sa.String(20),
            nullable=False,
            server_default=sa.text("'pending'"),
        ),
    )
    op.add_column(
        "commitment_jurors", sa.Column("responded_at", sa.DateTime(), nullable=True)
    )
    op.add_column("notifications", sa.Column("link", sa.String(500), nullable=True))


def downgrade() -> None:
    op.drop_column("notifications", "link")
    op.drop_column("commitment_jurors", "responded_at")
    op.drop_column("commitment_jurors", "invite_status")
