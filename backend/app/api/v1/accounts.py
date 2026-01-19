from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_session
from app.models.user import User
from app.schemas.accounts import AccountCreate, AccountRead, AccountUpdate
from app.services.accounts import AccountService

router = APIRouter(prefix="/accounts", tags=["Accounts"])


def get_service(session: AsyncSession = Depends(get_session)) -> AccountService:
    return AccountService(session)


@router.get("", response_model=list[AccountRead])
async def list_accounts(
    include_archived: bool = False,
    user: User = Depends(get_current_user),
    service: AccountService = Depends(get_service),
) -> list[AccountRead]:
    return await service.list(user, include_archived=include_archived)


@router.post("", response_model=AccountRead, status_code=status.HTTP_201_CREATED)
async def create_account(
    payload: AccountCreate,
    user: User = Depends(get_current_user),
    service: AccountService = Depends(get_service),
) -> AccountRead:
    return await service.create(user, payload)


@router.get("/{account_id}", response_model=AccountRead)
async def read_account(
    account_id: UUID,
    user: User = Depends(get_current_user),
    service: AccountService = Depends(get_service),
) -> AccountRead:
    return await service.read(user, account_id)


@router.patch("/{account_id}", response_model=AccountRead)
async def update_account(
    account_id: UUID,
    payload: AccountUpdate,
    user: User = Depends(get_current_user),
    service: AccountService = Depends(get_service),
) -> AccountRead:
    return await service.update(user, account_id, payload)


@router.post("/{account_id}/archive", response_model=AccountRead)
async def archive_account(
    account_id: UUID,
    user: User = Depends(get_current_user),
    service: AccountService = Depends(get_service),
) -> AccountRead:
    return await service.set_archived(user, account_id, archived=True)


@router.post("/{account_id}/unarchive", response_model=AccountRead)
async def unarchive_account(
    account_id: UUID,
    user: User = Depends(get_current_user),
    service: AccountService = Depends(get_service),
) -> AccountRead:
    return await service.set_archived(user, account_id, archived=False)


@router.delete("/{account_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_account(
    account_id: UUID,
    user: User = Depends(get_current_user),
    service: AccountService = Depends(get_service),
) -> None:
    await service.delete(user, account_id)
