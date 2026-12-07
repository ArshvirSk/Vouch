"""add reputation stakes

Revision ID: c8f9a0b1c2d3
Revises: b7e8f9a0b1c2
Create Date: 2026-12-08

Jurors can reserve reputation as a bond when joining a pool. An inaccurate
ballot slashes that bond; accurate or abstaining ballots release it. This is
an off-chain reputation bond (no transferable token).
"""

from typing import Union

from alembic import op
import sqlalchemy as sa

revision: str = "c8f9a0b1c2d3"
down_revision: Union[str, None] = "b7e8f9a0b1c2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TYPE reputationreason ADD VALUE IF NOT EXISTS 'jury_stake_slashed'"
    )
    op.add_column(
        "jury_pools",
        sa.Column("stake_slashed", sa.Float(), server_default=sa.text("0"), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("jury_pools", "stake_slashed")
