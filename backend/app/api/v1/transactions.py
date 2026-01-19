from __future__ import annotations

from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.errors import Unprocessable
from app.core.time import add_months, current_month
from app.db.session import get_session
from app.models.enums import CategoryKind
from app.models.user import User
from app.repositories.transactions import TransactionFilters
from app.schemas.transactions import (
    TransactionCreate,
    TransactionDeleteResponse,
    TransactionListResponse,
    TransactionRead,
    TransactionUpdate,
)
from app.services.transactions import TransactionService

router = APIRouter(prefix="/transactions", tags=["Transactions"])

SortOption = Literal["date", "-date", "amount", "-amount", "created", "-created"]


def get_service(session: AsyncSession = Depends(get_session)) -> TransactionService:
    return TransactionService(session)


@router.get("", response_model=TransactionListResponse)
async def list_transactions(
    user: User = Depends(get_current_user),
    service: TransactionService = Depends(get_service),
    date_from: date | None = None,
    date_to: date | None = None,
    account_id: Annotated[list[UUID] | None, Query()] = None,
    category_id: Annotated[list[UUID] | None, Query()] = None,
    tag_id: Annotated[list[UUID] | None, Query()] = None,
    kind: CategoryKind | None = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    min_amount_minor: Annotated[int | None, Query(ge=0)] = None,
    max_amount_minor: Annotated[int | None, Query(ge=0)] = None,
    sort: SortOption = "-date",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> TransactionListResponse:
    start = date_from or current_month(user.timezone)
    end = date_to or add_months(start, 1)
    if start >= end:
        raise Unprocessable(
            "The end date must be after the start date.",
            details=[
                {
                    "field": "date_to",
                    "code": "range",
                    "message": "Choose a date after the start date.",
                }
            ],
        )
    filters = TransactionFilters(
        date_from=start,
        date_to=end,
        account_ids=account_id or [],
        category_ids=category_id or [],
        tag_ids=tag_id or [],
        kind=kind,
        query=q.strip() if q and q.strip() else None,
        min_amount_minor=min_amount_minor,
        max_amount_minor=max_amount_minor,
    )
    return await service.search(user, filters, sort=sort, page=page, page_size=page_size)


@router.post("", response_model=TransactionRead, status_code=status.HTTP_201_CREATED)
async def create_transaction(
    payload: TransactionCreate,
    user: User = Depends(get_current_user),
    service: TransactionService = Depends(get_service),
) -> TransactionRead:
    return await service.create(user, payload)


@router.get("/{transaction_id}", response_model=TransactionRead)
async def read_transaction(
    transaction_id: UUID,
    user: User = Depends(get_current_user),
    service: TransactionService = Depends(get_service),
) -> TransactionRead:
    return await service.read(user, transaction_id)


@router.patch("/{transaction_id}", response_model=TransactionRead)
async def update_transaction(
    transaction_id: UUID,
    payload: TransactionUpdate,
    user: User = Depends(get_current_user),
    service: TransactionService = Depends(get_service),
) -> TransactionRead:
    return await service.update(user, transaction_id, payload)


@router.delete("/{transaction_id}", response_model=TransactionDeleteResponse)
async def delete_transaction(
    transaction_id: UUID,
    user: User = Depends(get_current_user),
    service: TransactionService = Depends(get_service),
) -> TransactionDeleteResponse:
    return await service.delete(user, transaction_id)


@router.post("/{transaction_id}/restore", response_model=TransactionRead)
async def restore_transaction(
    transaction_id: UUID,
    user: User = Depends(get_current_user),
    service: TransactionService = Depends(get_service),
) -> TransactionRead:
    return await service.restore(user, transaction_id)
