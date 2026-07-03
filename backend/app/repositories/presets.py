from __future__ import annotations

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.planning import SavedView


class SavedViewRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_for_user(self, user_id: UUID) -> list[SavedView]:
        stmt = (
            select(SavedView)
            .where(SavedView.user_id == user_id)
            .order_by(func.lower(SavedView.name))
        )
        return list((await self.session.execute(stmt)).scalars())

    async def get(self, user_id: UUID, view_id: UUID) -> SavedView | None:
        stmt = select(SavedView).where(SavedView.id == view_id, SavedView.user_id == user_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def by_name(self, user_id: UUID, name: str) -> SavedView | None:
        stmt = select(SavedView).where(
            SavedView.user_id == user_id, func.lower(SavedView.name) == name.lower()
        )
        return (await self.session.execute(stmt)).scalars().first()

    async def create(self, *, user_id: UUID, name: str, params: dict) -> SavedView:
        view = SavedView(user_id=user_id, name=name, params=params)
        self.session.add(view)
        await self.session.flush()
        return view

    async def delete(self, view: SavedView) -> None:
        await self.session.delete(view)


__all__ = ["SavedViewRepository"]
