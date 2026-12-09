"""add notification preferences and WhatsApp state

Revision ID: h4c5d6e7f8a9
Revises: g3b4c5d6e7f8
Create Date: 2026-12-09
"""

from typing import Union

from alembic import op
import sqlalchemy as sa

revision: str = "h4c5d6e7f8a9"
down_revision: Union[str, None] = "g3b4c5d6e7f8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "preferred_channel",
            sa.String(20),
            nullable=False,
            server_default=sa.text("'email'"),
        ),
    )
    op.add_column(
        "users",
        sa.Column("locale", sa.String(5), nullable=False, server_default=sa.text("'en'")),
    )
    op.add_column("users", sa.Column("phone_number", sa.String(20), nullable=True))
    op.add_column(
        "notifications", sa.Column("delivery_channel", sa.String(100), nullable=True)
    )
    op.add_column(
        "notifications",
        sa.Column(
            "delivery_attempts",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
    )


def downgrade() -> None:
    op.drop_column("notifications", "delivery_attempts")
    op.drop_column("notifications", "delivery_channel")
    op.drop_column("users", "phone_number")
    op.drop_column("users", "locale")
    op.drop_column("users", "preferred_channel")
