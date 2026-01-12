from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import CategoryKind
from app.models.finance import Category

DEFAULT_CATEGORIES: tuple[tuple[str, CategoryKind, str, str], ...] = (
    ("Housing", CategoryKind.EXPENSE, "#4F46E5", "home"),
    ("Groceries", CategoryKind.EXPENSE, "#0E9384", "cart"),
    ("Dining", CategoryKind.EXPENSE, "#D97706", "utensils"),
    ("Transport", CategoryKind.EXPENSE, "#BE123C", "car"),
    ("Utilities", CategoryKind.EXPENSE, "#0369A1", "bolt"),
    ("Health", CategoryKind.EXPENSE, "#7C3AED", "heart"),
    ("Entertainment", CategoryKind.EXPENSE, "#DB2777", "ticket"),
    ("Shopping", CategoryKind.EXPENSE, "#65A30D", "bag"),
    ("Subscriptions", CategoryKind.EXPENSE, "#0891B2", "repeat"),
    ("Travel", CategoryKind.EXPENSE, "#EA580C", "plane"),
    ("Education", CategoryKind.EXPENSE, "#4338CA", "book"),
    ("Other", CategoryKind.EXPENSE, "#64748B", "dots"),
    ("Salary", CategoryKind.INCOME, "#047857", "wallet"),
    ("Freelance", CategoryKind.INCOME, "#0F766E", "briefcase"),
    ("Investments", CategoryKind.INCOME, "#15803D", "chart"),
    ("Other Income", CategoryKind.INCOME, "#475569", "plus"),
)


class CategoryRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def seed_defaults(self, user_id: UUID) -> list[Category]:
        categories = [
            Category(
                user_id=user_id,
                name=name,
                kind=kind,
                color=color,
                icon=icon,
                is_system=True,
                sort_order=index,
            )
            for index, (name, kind, color, icon) in enumerate(DEFAULT_CATEGORIES)
        ]
        self.session.add_all(categories)
        await self.session.flush()
        return categories

    async def list_for_user(
        self, user_id: UUID, *, include_archived: bool = False
    ) -> list[Category]:
        stmt = select(Category).where(Category.user_id == user_id)
        if not include_archived:
            stmt = stmt.where(Category.is_archived.is_(False))
        stmt = stmt.order_by(Category.kind, Category.sort_order, Category.name)
        result = await self.session.execute(stmt)
        return list(result.scalars())
