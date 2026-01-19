from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from uuid import UUID

from sqlalchemy import and_, case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import CategoryKind
from app.models.finance import Category, Transaction


@dataclass(slots=True)
class SummaryRow:
    transaction_count: int
    expense_transaction_count: int
    income_minor: int
    expense_minor: int


@dataclass(slots=True)
class CategorySpendRow:
    category_id: UUID
    name: str
    color: str | None
    is_archived: bool
    spent_minor: int
    transaction_count: int


class AnalyticsRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def _range(self, user_id: UUID, start: date, end: date) -> list:
        return [
            Transaction.user_id == user_id,
            Transaction.deleted_at.is_(None),
            Transaction.transaction_date >= start,
            Transaction.transaction_date < end,
        ]

    async def summary(self, user_id: UUID, start: date, end: date) -> SummaryRow:
        income = func.coalesce(
            func.sum(
                case((Transaction.kind == CategoryKind.INCOME, Transaction.amount_minor), else_=0)
            ),
            0,
        )
        expense = func.coalesce(
            func.sum(
                case((Transaction.kind == CategoryKind.EXPENSE, Transaction.amount_minor), else_=0)
            ),
            0,
        )
        row = (
            await self.session.execute(
                select(
                    func.count(Transaction.id),
                    func.count(case((Transaction.kind == CategoryKind.EXPENSE, Transaction.id))),
                    income,
                    expense,
                ).where(*self._range(user_id, start, end))
            )
        ).one()
        return SummaryRow(
            transaction_count=int(row[0] or 0),
            expense_transaction_count=int(row[1] or 0),
            income_minor=int(row[2] or 0),
            expense_minor=int(row[3] or 0),
        )

    async def monthly_totals(
        self, user_id: UUID, start: date, end: date
    ) -> dict[str, tuple[int, int]]:
        month = func.to_char(Transaction.transaction_date, "YYYY-MM")
        income = func.coalesce(
            func.sum(
                case((Transaction.kind == CategoryKind.INCOME, Transaction.amount_minor), else_=0)
            ),
            0,
        )
        expense = func.coalesce(
            func.sum(
                case((Transaction.kind == CategoryKind.EXPENSE, Transaction.amount_minor), else_=0)
            ),
            0,
        )
        rows = (
            await self.session.execute(
                select(month, income, expense)
                .where(*self._range(user_id, start, end))
                .group_by(month)
            )
        ).all()
        return {str(row[0]): (int(row[1] or 0), int(row[2] or 0)) for row in rows}

    async def category_spend(self, user_id: UUID, start: date, end: date) -> list[CategorySpendRow]:
        spent = func.sum(Transaction.amount_minor)
        rows = (
            await self.session.execute(
                select(
                    Category.id,
                    Category.name,
                    Category.color,
                    Category.is_archived,
                    spent,
                    func.count(Transaction.id),
                )
                .join(
                    Transaction,
                    and_(
                        Transaction.category_id == Category.id,
                        Transaction.user_id == Category.user_id,
                    ),
                )
                .where(
                    *self._range(user_id, start, end),
                    Transaction.kind == CategoryKind.EXPENSE,
                )
                .group_by(Category.id)
                .order_by(spent.desc(), Category.name)
            )
        ).all()
        return [
            CategorySpendRow(
                category_id=row[0],
                name=row[1],
                color=row[2],
                is_archived=bool(row[3]),
                spent_minor=int(row[4] or 0),
                transaction_count=int(row[5] or 0),
            )
            for row in rows
        ]
