"""add account deletion marker, encrypt stored phone numbers

Revision ID: r4a5b6c7d8e9
Revises: q3f4a5b6c7d8
Create Date: 2026-12-11
"""

from typing import Union

from alembic import op
import sqlalchemy as sa

from app.services.field_crypto import decrypt_phone, encrypt_phone, is_encrypted

revision: str = "r4a5b6c7d8e9"
down_revision: Union[str, None] = "q3f4a5b6c7d8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("deleted_at", sa.DateTime(), nullable=True))
    op.alter_column(
        "users",
        "phone_number",
        existing_type=sa.String(20),
        type_=sa.String(255),
        existing_nullable=True,
    )

    bind = op.get_bind()
    rows = bind.execute(
        sa.text("SELECT id, phone_number FROM users WHERE phone_number IS NOT NULL")
    ).fetchall()
    for user_id, phone in rows:
        if phone and not is_encrypted(phone):
            bind.execute(
                sa.text("UPDATE users SET phone_number = :value WHERE id = :id"),
                {"value": encrypt_phone(phone), "id": user_id},
            )


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(
        sa.text("SELECT id, phone_number FROM users WHERE phone_number IS NOT NULL")
    ).fetchall()
    for user_id, phone in rows:
        plain = decrypt_phone(phone)
        bind.execute(
            sa.text("UPDATE users SET phone_number = :value WHERE id = :id"),
            {"value": plain, "id": user_id},
        )

    op.alter_column(
        "users",
        "phone_number",
        existing_type=sa.String(255),
        type_=sa.String(20),
        existing_nullable=True,
    )
    op.drop_column("users", "deleted_at")
