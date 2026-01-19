from __future__ import annotations

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.finance import Tag, TransactionTag


class TagRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_for_user(self, user_id: UUID) -> list[Tag]:
        stmt = select(Tag).where(Tag.user_id == user_id).order_by(func.lower(Tag.name))
        return list((await self.session.execute(stmt)).scalars())

    async def get(self, user_id: UUID, tag_id: UUID) -> Tag | None:
        stmt = select(Tag).where(Tag.id == tag_id, Tag.user_id == user_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def get_many(self, user_id: UUID, tag_ids: set[UUID]) -> dict[UUID, Tag]:
        if not tag_ids:
            return {}
        stmt = select(Tag).where(Tag.user_id == user_id, Tag.id.in_(tag_ids))
        return {tag.id: tag for tag in (await self.session.execute(stmt)).scalars()}

    async def by_name(self, user_id: UUID, name: str) -> Tag | None:
        stmt = select(Tag).where(Tag.user_id == user_id, func.lower(Tag.name) == name.lower())
        return (await self.session.execute(stmt)).scalars().first()

    async def create(self, *, user_id: UUID, name: str, color: str | None) -> Tag:
        tag = Tag(user_id=user_id, name=name, color=color)
        self.session.add(tag)
        await self.session.flush()
        return tag

    async def delete(self, tag: Tag) -> None:
        await self.session.delete(tag)

    async def links_for(self, transaction_ids: list[UUID]) -> dict[UUID, list[Tag]]:
        if not transaction_ids:
            return {}
        stmt = (
            select(TransactionTag.transaction_id, Tag)
            .join(Tag, Tag.id == TransactionTag.tag_id)
            .where(TransactionTag.transaction_id.in_(transaction_ids))
            .order_by(func.lower(Tag.name))
        )
        grouped: dict[UUID, list[Tag]] = {}
        for transaction_id, tag in (await self.session.execute(stmt)).all():
            grouped.setdefault(transaction_id, []).append(tag)
        return grouped

    async def replace_links(self, transaction_id: UUID, user_id: UUID, tag_ids: list[UUID]) -> None:
        desired = list(dict.fromkeys(tag_ids))
        existing = (
            await self.session.execute(
                select(TransactionTag).where(TransactionTag.transaction_id == transaction_id)
            )
        ).scalars()
        current: dict[UUID, TransactionTag] = {}
        for link in existing:
            current[link.tag_id] = link
        for tag_id, link in current.items():
            if tag_id not in desired:
                await self.session.delete(link)
        for tag_id in desired:
            if tag_id not in current:
                self.session.add(
                    TransactionTag(transaction_id=transaction_id, tag_id=tag_id, user_id=user_id)
                )
