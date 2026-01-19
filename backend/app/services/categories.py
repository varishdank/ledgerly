from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Conflict, NotFound
from app.models.enums import CategoryKind
from app.models.finance import Category
from app.models.user import User
from app.repositories.categories import CategoryRepository
from app.schemas.categories import CategoryCreate, CategoryRead, CategoryUpdate


class CategoryService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.categories = CategoryRepository(session)

    async def list(
        self,
        user: User,
        *,
        kind: CategoryKind | None = None,
        include_archived: bool = False,
    ) -> list[CategoryRead]:
        categories = await self.categories.list_for_user(
            user.id, include_archived=include_archived, kind=kind
        )
        return [CategoryRead.from_category(category) for category in categories]

    async def create(self, user: User, payload: CategoryCreate) -> CategoryRead:
        try:
            category = await self.categories.create(
                user_id=user.id,
                name=payload.name,
                kind=payload.kind,
                color=payload.color,
                icon=payload.icon,
                sort_order=payload.sort_order,
            )
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise self._duplicate_name() from exc
        return CategoryRead.from_category(category)

    async def update(self, user: User, category_id: UUID, payload: CategoryUpdate) -> CategoryRead:
        category = await self._get(user, category_id)
        if payload.name is not None:
            category.name = payload.name
        if "color" in payload.model_fields_set:
            category.color = payload.color
        if "icon" in payload.model_fields_set:
            category.icon = payload.icon
        if payload.sort_order is not None:
            category.sort_order = payload.sort_order
        category.updated_at = datetime.now(UTC)
        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise self._duplicate_name() from exc
        return CategoryRead.from_category(category)

    async def set_archived(self, user: User, category_id: UUID, *, archived: bool) -> CategoryRead:
        category = await self._get(user, category_id)
        if category.is_archived == archived:
            return CategoryRead.from_category(category)
        if not archived:
            duplicate = await self.categories.by_name(user.id, category.name, category.kind)
            if duplicate is not None and duplicate.id != category.id and not duplicate.is_archived:
                raise self._duplicate_name()
        category.is_archived = archived
        category.updated_at = datetime.now(UTC)
        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise self._duplicate_name() from exc
        return CategoryRead.from_category(category)

    async def _get(self, user: User, category_id: UUID) -> Category:
        category = await self.categories.get(user.id, category_id)
        if category is None:
            raise NotFound("Category not found.")
        return category

    @staticmethod
    def _duplicate_name() -> Conflict:
        return Conflict(
            "An active category with this name already exists.",
            code="duplicate_category",
            details=[{"field": "name", "code": "duplicate", "message": "Name is already in use."}],
        )
