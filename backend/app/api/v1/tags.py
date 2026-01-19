from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_session
from app.models.user import User
from app.schemas.tags import TagCreate, TagRead
from app.services.tags import TagService

router = APIRouter(prefix="/tags", tags=["Tags"])


def get_service(session: AsyncSession = Depends(get_session)) -> TagService:
    return TagService(session)


@router.get("", response_model=list[TagRead])
async def list_tags(
    user: User = Depends(get_current_user),
    service: TagService = Depends(get_service),
) -> list[TagRead]:
    return await service.list(user)


@router.post("", response_model=TagRead, status_code=status.HTTP_201_CREATED)
async def create_tag(
    payload: TagCreate,
    user: User = Depends(get_current_user),
    service: TagService = Depends(get_service),
) -> TagRead:
    return await service.create(user, payload)


@router.delete("/{tag_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_tag(
    tag_id: UUID,
    user: User = Depends(get_current_user),
    service: TagService = Depends(get_service),
) -> None:
    await service.delete(user, tag_id)
