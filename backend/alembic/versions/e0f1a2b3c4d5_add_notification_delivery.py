"""add notification delivery state

Revision ID: e0f1a2b3c4d5
Revises: d9e0f1a2b3c4
Create Date: 2026-12-08
"""

from typing import Union

from alembic import op
import sqlalchemy as sa

revision: str = "e0f1a2b3c4d5"
down_revision: Union[str, None] = "d9e0f1a2b3c4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "notifications", sa.Column("delivered_at", sa.DateTime(), nullable=True)
    )
    op.add_column(
        "notifications", sa.Column("delivery_error", sa.String(500), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("notifications", "delivery_error")
    op.drop_column("notifications", "delivered_at")
