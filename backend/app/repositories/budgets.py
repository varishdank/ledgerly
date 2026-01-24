from __future__ import annotations

from datetime import date
from uuid import UUID

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import CategoryKind
from app.models.finance import Category, Transaction
from app.models.planning import Budget


class BudgetRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_for_month(
        self, user_id: UUID, period_start: date
    ) -> list[tuple[Budget, Category]]:
        stmt = (
            select(Budget, Category)
            .join(
                Category,
                and_(Category.id == Budget.category_id, Category.user_id == Budget.user_id),
            )
            .where(Budget.user_id == user_id, Budget.period_start == period_start)
            .order_by(Category.name)
        )
        rows = (await self.session.execute(stmt)).all()
        return [(budget, category) for budget, category in rows]

    async def spent_by_category(self, user_id: UUID, start: date, end: date) -> dict[UUID, int]:
        stmt = (
            select(
                Transaction.category_id,
                func.coalesce(func.sum(Transaction.amount_minor), 0),
            )
            .where(
                Transaction.user_id == user_id,
                Transaction.deleted_at.is_(None),
                Transaction.kind == CategoryKind.EXPENSE,
                Transaction.transaction_date >= start,
                Transaction.transaction_date < end,
            )
            .group_by(Transaction.category_id)
        )
        rows = (await self.session.execute(stmt)).all()
        return {category_id: int(total) for category_id, total in rows}

    async def get(self, user_id: UUID, budget_id: UUID) -> Budget | None:
        stmt = select(Budget).where(Budget.id == budget_id, Budget.user_id == user_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def get_by_category(
        self, user_id: UUID, category_id: UUID, period_start: date
    ) -> Budget | None:
        stmt = select(Budget).where(
            Budget.user_id == user_id,
            Budget.category_id == category_id,
            Budget.period_start == period_start,
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def create(
        self,
        *,
        user_id: UUID,
        category_id: UUID,
        period_start: date,
        limit_minor: int,
    ) -> Budget:
        budget = Budget(
            user_id=user_id,
            category_id=category_id,
            period_start=period_start,
            limit_minor=limit_minor,
        )
        self.session.add(budget)
        await self.session.flush()
        return budget

    async def delete(self, budget: Budget) -> None:
        await self.session.delete(budget)
