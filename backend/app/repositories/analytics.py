from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from uuid import UUID

from sqlalchemy import and_, case, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from app.models.enums import CategoryKind
from app.models.finance import Account, Category, Transaction, TransactionTag
from app.repositories.transactions import TransactionFilters


@dataclass(slots=True)
class SummaryRow:
    transaction_count: int
    expense_transaction_count: int
    income_minor: int
    expense_minor: int
    income_transaction_count: int = 0


@dataclass(slots=True)
class CategorySpendRow:
    category_id: UUID
    name: str
    color: str | None
    is_archived: bool
    spent_minor: int
    transaction_count: int


@dataclass(slots=True)
class TopTransactionRow:
    transaction: Transaction
    account_name: str
    category_name: str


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

    def _report_conditions(
        self, user_id: UUID, filters: TransactionFilters
    ) -> list[ColumnElement[bool]]:
        conditions: list[ColumnElement[bool]] = [
            Transaction.user_id == user_id,
            Transaction.deleted_at.is_(None),
            Transaction.transaction_date >= filters.date_from,
            Transaction.transaction_date < filters.date_to,
        ]
        if filters.account_ids:
            conditions.append(Transaction.account_id.in_(filters.account_ids))
        if filters.category_ids:
            conditions.append(Transaction.category_id.in_(filters.category_ids))
        if filters.tag_ids:
            tagged = select(TransactionTag.transaction_id).where(
                TransactionTag.user_id == user_id,
                TransactionTag.tag_id.in_(filters.tag_ids),
            )
            conditions.append(Transaction.id.in_(tagged))
        if filters.kind is not None:
            conditions.append(Transaction.kind == filters.kind)
        if filters.query:
            pattern = f"%{filters.query.lower()}%"
            conditions.append(
                func.lower(Transaction.description).like(pattern)
                | func.lower(func.coalesce(Transaction.notes, "")).like(pattern)
            )
        if filters.min_amount_minor is not None:
            conditions.append(Transaction.amount_minor >= filters.min_amount_minor)
        if filters.max_amount_minor is not None:
            conditions.append(Transaction.amount_minor <= filters.max_amount_minor)
        return conditions

    async def filtered_summary(self, user_id: UUID, filters: TransactionFilters) -> SummaryRow:
        return await self._summary_with(user_id, self._report_conditions(user_id, filters))

    async def filtered_monthly(
        self, user_id: UUID, filters: TransactionFilters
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
                .where(*self._report_conditions(user_id, filters))
                .group_by(month)
            )
        ).all()
        return {str(row[0]): (int(row[1] or 0), int(row[2] or 0)) for row in rows}

    async def filtered_category_spend(
        self, user_id: UUID, filters: TransactionFilters
    ) -> list[CategorySpendRow]:
        spent = func.sum(Transaction.amount_minor)
        conditions = self._report_conditions(user_id, filters)
        # Breakdown follows the kind filter: income mode breaks down income
        # categories instead of (always) expenses.
        conditions.append(Transaction.kind == (filters.kind or CategoryKind.EXPENSE))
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
                .where(*conditions)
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

    async def top_transactions(
        self, user_id: UUID, filters: TransactionFilters, *, limit: int = 10
    ) -> list[TopTransactionRow]:
        conditions = self._report_conditions(user_id, filters)
        stmt = (
            select(Transaction, Account.name, Category.name)
            .join(
                Account,
                and_(
                    Account.id == Transaction.account_id,
                    Account.user_id == Transaction.user_id,
                ),
            )
            .join(
                Category,
                and_(
                    Category.id == Transaction.category_id,
                    Category.user_id == Transaction.user_id,
                ),
            )
            .where(*conditions)
            .order_by(
                Transaction.amount_minor.desc(),
                Transaction.transaction_date.desc(),
                Transaction.id.desc(),
            )
            .limit(limit)
        )
        rows = (await self.session.execute(stmt)).all()
        return [
            TopTransactionRow(transaction=row[0], account_name=row[1], category_name=row[2])
            for row in rows
        ]

    async def summary(self, user_id: UUID, start: date, end: date) -> SummaryRow:
        return await self._summary_with(user_id, self._range(user_id, start, end))

    async def _summary_with(
        self, user_id: UUID, conditions: list[ColumnElement[bool]]
    ) -> SummaryRow:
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
                    func.count(case((Transaction.kind == CategoryKind.INCOME, Transaction.id))),
                ).where(*conditions)
            )
        ).one()
        return SummaryRow(
            transaction_count=int(row[0] or 0),
            expense_transaction_count=int(row[1] or 0),
            income_minor=int(row[2] or 0),
            expense_minor=int(row[3] or 0),
            income_transaction_count=int(row[4] or 0),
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

    async def daily_spending(self, user_id: UUID, start: date, end: date) -> dict[date, int]:
        """Expense totals per day in [start, end), for trend lines."""
        spent = func.coalesce(func.sum(Transaction.amount_minor), 0)
        rows = (
            await self.session.execute(
                select(Transaction.transaction_date, spent)
                .where(
                    *self._range(user_id, start, end),
                    Transaction.kind == CategoryKind.EXPENSE,
                )
                .group_by(Transaction.transaction_date)
            )
        ).all()
        return {row[0]: int(row[1] or 0) for row in rows}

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
