"""add accountable party to commitments

Revision ID: d3a4b5c6e7f8
Revises: a9b8c7d6e5f4
Create Date: 2026-12-07

Civic commitments are logged by residents but belong to a public figure.
Reputation must follow that figure, so commitments carry an explicit
accountable party separate from the author/submitter.
"""

from typing import Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "d3a4b5c6e7f8"
down_revision: Union[str, None] = "a9b8c7d6e5f4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "commitments",
        sa.Column("accountable_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_commitments_accountable_id_users",
        "commitments",
        "users",
        ["accountable_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_commitments_accountable", "commitments", ["accountable_id"])


def downgrade() -> None:
    op.drop_index("ix_commitments_accountable", table_name="commitments")
    op.drop_constraint(
        "fk_commitments_accountable_id_users", "commitments", type_="foreignkey"
    )
    op.drop_column("commitments", "accountable_id")
