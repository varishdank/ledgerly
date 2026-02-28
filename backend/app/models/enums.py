from __future__ import annotations

from enum import StrEnum

from sqlalchemy import Enum as SAEnum


class AccountType(StrEnum):
    CHECKING = "checking"
    SAVINGS = "savings"
    CASH = "cash"
    CREDIT_CARD = "credit_card"


class CategoryKind(StrEnum):
    INCOME = "income"
    EXPENSE = "expense"


# PostgreSQL requires both sides of a composite foreign key to share one type, so
# transactions.kind reuses category_kind instead of declaring a parallel enum.
TransactionKind = CategoryKind


class GoalStatus(StrEnum):
    ACTIVE = "active"
    ARCHIVED = "archived"


class GoalCadence(StrEnum):
    WEEKLY = "weekly"
    MONTHLY = "monthly"


class ImportStatus(StrEnum):
    ANALYZED = "analyzed"
    MAPPED = "mapped"
    COMMITTED = "committed"
    FAILED = "failed"


class ImportRowStatus(StrEnum):
    VALID = "valid"
    INVALID = "invalid"
    DUPLICATE = "duplicate"
    IMPORTED = "imported"


def enum_type(enum_cls: type[StrEnum], name: str) -> SAEnum:
    """Store the string values (not member names) in PostgreSQL enums."""
    return SAEnum(
        enum_cls,
        name=name,
        native_enum=True,
        values_callable=lambda members: [member.value for member in members],
    )
