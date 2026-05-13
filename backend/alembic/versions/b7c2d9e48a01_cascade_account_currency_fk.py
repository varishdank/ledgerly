"""cascade account deletion via the currency composite FK

Revision ID: b7c2d9e48a01
Revises: 4937ab40bb7c
Create Date: 2026-06-30 21:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "b7c2d9e48a01"
down_revision: str | None = "4937ab40bb7c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint("accounts_currency_fk", "accounts", type_="foreignkey")
    op.create_foreign_key(
        "accounts_currency_fk",
        "accounts",
        "users",
        ["user_id", "currency"],
        ["id", "base_currency"],
        ondelete="CASCADE",
    )


def downgrade() -> None:
    op.drop_constraint("accounts_currency_fk", "accounts", type_="foreignkey")
    op.create_foreign_key(
        "accounts_currency_fk",
        "accounts",
        "users",
        ["user_id", "currency"],
        ["id", "base_currency"],
    )
