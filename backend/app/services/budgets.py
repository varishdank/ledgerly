from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFound, Unprocessable
from app.core.time import add_months, current_month, month_bounds, parse_month
from app.models.enums import CategoryKind
from app.models.finance import Category
from app.models.planning import Budget
from app.models.user import User
from app.repositories.budgets import BudgetRepository
from app.repositories.categories import CategoryRepository
from app.schemas.budgets import (
    BudgetItem,
    BudgetResponse,
    BudgetSuggestion,
    BudgetSuggestionsResponse,
    BudgetSummary,
    BudgetUpsert,
)

SUGGESTION_MONTHS = 3
ROUNDING_STEP = 100


class BudgetService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.budgets = BudgetRepository(session)
        self.categories = CategoryRepository(session)

    async def month_view(self, user: User, month: str | None) -> BudgetResponse:
        period_start = parse_month(month) if month else current_month(user.timezone)
        start, end = month_bounds(period_start)
        rows = await self.budgets.list_for_month(user.id, period_start)
        spent = await self.budgets.spent_by_category(user.id, start, end)

        items = [
            self._to_item(budget, category, spent.get(category.id, 0)) for budget, category in rows
        ]
        budgeted = sum(item.limit_minor for item in items)
        total_spent = sum(item.spent_minor for item in items)
        return BudgetResponse(
            month=period_start.strftime("%Y-%m"),
            currency=user.base_currency,
            summary=BudgetSummary(
                budgeted_minor=budgeted,
                spent_minor=total_spent,
                remaining_minor=budgeted - total_spent,
            ),
            items=items,
            generated_at=datetime.now(UTC),
        )

    async def upsert(self, user: User, payload: BudgetUpsert) -> tuple[BudgetItem, bool]:
        period_start = parse_month(payload.month)
        category = await self.categories.get(user.id, payload.category_id)
        if category is None:
            raise NotFound("Category not found.")
        if category.kind != CategoryKind.EXPENSE:
            raise Unprocessable(
                "Budgets can only be set for expense categories.",
                details=[
                    {
                        "field": "category_id",
                        "code": "income_category",
                        "message": "Choose an expense category.",
                    }
                ],
            )
        if category.is_archived:
            raise Unprocessable(
                "Archived categories cannot receive a budget.",
                details=[
                    {
                        "field": "category_id",
                        "code": "archived",
                        "message": "Restore the category first.",
                    }
                ],
            )

        budget = await self.budgets.get_by_category(user.id, category.id, period_start)
        created = budget is None
        if budget is None:
            budget = await self.budgets.create(
                user_id=user.id,
                category_id=category.id,
                period_start=period_start,
                limit_minor=payload.limit_minor,
            )
        else:
            budget.limit_minor = payload.limit_minor
            budget.updated_at = datetime.now(UTC)

        start, end = month_bounds(period_start)
        spent = await self.budgets.spent_by_category(user.id, start, end)
        await self.session.commit()
        return self._to_item(budget, category, spent.get(category.id, 0)), created

    async def delete(self, user: User, budget_id: UUID) -> None:
        budget = await self.budgets.get(user.id, budget_id)
        if budget is None:
            raise NotFound("Budget not found.")
        await self.budgets.delete(budget)
        await self.session.commit()

    async def suggestions(self, user: User, month: str | None) -> BudgetSuggestionsResponse:
        period_start = parse_month(month) if month else current_month(user.timezone)
        window_start = add_months(period_start, -SUGGESTION_MONTHS)
        totals = await self.budgets.spent_by_category(user.id, window_start, period_start)
        categories = await self.categories.list_for_user(
            user.id, kind=CategoryKind.EXPENSE, include_archived=False
        )

        items: list[BudgetSuggestion] = []
        for category in categories:
            total = totals.get(category.id, 0)
            average = round(total / SUGGESTION_MONTHS)
            # Round up to whole pounds so suggestions read like limits a
            # person would actually set, not like computed averages.
            suggested = ((average + ROUNDING_STEP - 1) // ROUNDING_STEP) * ROUNDING_STEP
            items.append(
                BudgetSuggestion(
                    category_id=category.id,
                    name=category.name,
                    average_minor=average,
                    suggested_limit_minor=suggested,
                    months_considered=SUGGESTION_MONTHS,
                )
            )
        return BudgetSuggestionsResponse(month=period_start.strftime("%Y-%m"), items=items)

    @staticmethod
    def _to_item(budget: Budget, category: Category, spent_minor: int) -> BudgetItem:
        limit = budget.limit_minor
        return BudgetItem(
            id=budget.id,
            category_id=category.id,
            category_name=category.name,
            category_color=category.color,
            is_archived=category.is_archived,
            limit_minor=limit,
            spent_minor=spent_minor,
            remaining_minor=limit - spent_minor,
            used_pct=round(spent_minor / limit, 4),
            overspent=spent_minor > limit,
        )


__all__ = ["BudgetService"]
