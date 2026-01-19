from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_session
from app.models.enums import CategoryKind
from app.models.user import User
from app.schemas.categories import CategoryCreate, CategoryRead, CategoryUpdate
from app.services.categories import CategoryService

router = APIRouter(prefix="/categories", tags=["Categories"])


def get_service(session: AsyncSession = Depends(get_session)) -> CategoryService:
    return CategoryService(session)


@router.get("", response_model=list[CategoryRead])
async def list_categories(
    kind: CategoryKind | None = None,
    include_archived: bool = False,
    user: User = Depends(get_current_user),
    service: CategoryService = Depends(get_service),
) -> list[CategoryRead]:
    return await service.list(user, kind=kind, include_archived=include_archived)


@router.post("", response_model=CategoryRead, status_code=status.HTTP_201_CREATED)
async def create_category(
    payload: CategoryCreate,
    user: User = Depends(get_current_user),
    service: CategoryService = Depends(get_service),
) -> CategoryRead:
    return await service.create(user, payload)


@router.patch("/{category_id}", response_model=CategoryRead)
async def update_category(
    category_id: UUID,
    payload: CategoryUpdate,
    user: User = Depends(get_current_user),
    service: CategoryService = Depends(get_service),
) -> CategoryRead:
    return await service.update(user, category_id, payload)


@router.post("/{category_id}/archive", response_model=CategoryRead)
async def archive_category(
    category_id: UUID,
    user: User = Depends(get_current_user),
    service: CategoryService = Depends(get_service),
) -> CategoryRead:
    return await service.set_archived(user, category_id, archived=True)


@router.post("/{category_id}/unarchive", response_model=CategoryRead)
async def unarchive_category(
    category_id: UUID,
    user: User = Depends(get_current_user),
    service: CategoryService = Depends(get_service),
) -> CategoryRead:
    return await service.set_archived(user, category_id, archived=False)
