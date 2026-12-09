"""add WhatsApp opt-in and opt-out timestamps

Revision ID: j6e7f8a9b0c1
Revises: i5d6e7f8a9b0
Create Date: 2026-12-09
"""

from typing import Union

from alembic import op
import sqlalchemy as sa

revision: str = "j6e7f8a9b0c1"
down_revision: Union[str, None] = "i5d6e7f8a9b0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("whatsapp_opt_in_at", sa.DateTime(), nullable=True))
    op.add_column("users", sa.Column("whatsapp_opt_out_at", sa.DateTime(), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "whatsapp_opt_out_at")
    op.drop_column("users", "whatsapp_opt_in_at")
