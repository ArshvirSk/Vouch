"""allow system reports in the moderation queue

Revision ID: p2e3f4a5b6c7
Revises: o1d2e3f4a5b6
Create Date: 2026-12-09
"""

from typing import Union

from alembic import op
import sqlalchemy as sa

revision: str = "p2e3f4a5b6c7"
down_revision: Union[str, None] = "o1d2e3f4a5b6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("reports", "reporter_id", nullable=True)
    op.add_column(
        "reports",
        sa.Column(
            "kind",
            sa.String(length=50),
            nullable=False,
            server_default=sa.text("'user'"),
        ),
    )


def downgrade() -> None:
    op.execute("DELETE FROM reports WHERE reporter_id IS NULL")
    op.drop_column("reports", "kind")
    op.alter_column("reports", "reporter_id", nullable=False)
