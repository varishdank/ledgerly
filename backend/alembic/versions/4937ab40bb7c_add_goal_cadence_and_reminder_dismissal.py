"""add goal cadence and reminder dismissal

Revision ID: 4937ab40bb7c
Revises: f5aa4156297a
Create Date: 2026-12-14 03:54:49.847258
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "4937ab40bb7c"
down_revision: str | None = "f5aa4156297a"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

goal_cadence = sa.Enum("weekly", "monthly", name="goal_cadence")


def upgrade() -> None:
    goal_cadence.create(op.get_bind(), checkfirst=True)
    op.add_column("savings_goals", sa.Column("cadence", goal_cadence, nullable=True))
    op.add_column("savings_goals", sa.Column("reminder_dismissed_period", sa.Date(), nullable=True))


def downgrade() -> None:
    op.drop_column("savings_goals", "reminder_dismissed_period")
    op.drop_column("savings_goals", "cadence")
    goal_cadence.drop(op.get_bind(), checkfirst=True)
