"""add commitment_expired reputation reason

Revision ID: e4b5c6d7f8a9
Revises: d3a4b5c6e7f8
Create Date: 2026-12-07

Expiring without evidence used to create no reputation event at all, so a
promise could be quietly abandoned for free. Add a dedicated reason so the
penalty is explicit in the event history.
"""

from typing import Union

from alembic import op

revision: str = "e4b5c6d7f8a9"
down_revision: Union[str, None] = "d3a4b5c6e7f8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # PostgreSQL 12+ allows adding an enum value inside a transaction, but
    # the new value cannot be used until the transaction commits.
    op.execute(
        "ALTER TYPE reputationreason ADD VALUE IF NOT EXISTS 'commitment_expired'"
    )


def downgrade() -> None:
    # PostgreSQL has no supported way to remove a single enum value; leaving
    # it in place is harmless and keeps existing event history readable.
    pass
