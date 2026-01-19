from __future__ import annotations

from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Conflict, NotFound
from app.models.user import User
from app.repositories.tags import TagRepository
from app.schemas.tags import TagCreate, TagRead


class TagService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.tags = TagRepository(session)

    async def list(self, user: User) -> list[TagRead]:
        tags = await self.tags.list_for_user(user.id)
        return [TagRead.from_tag(tag) for tag in tags]

    async def create(self, user: User, payload: TagCreate) -> TagRead:
        try:
            tag = await self.tags.create(user_id=user.id, name=payload.name, color=payload.color)
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise Conflict(
                "A tag with this name already exists.",
                code="duplicate_tag",
                details=[
                    {"field": "name", "code": "duplicate", "message": "Name is already in use."}
                ],
            ) from exc
        return TagRead.from_tag(tag)

    async def delete(self, user: User, tag_id: UUID) -> None:
        tag = await self.tags.get(user.id, tag_id)
        if tag is None:
            raise NotFound("Tag not found.")
        await self.tags.delete(tag)
        await self.session.commit()
