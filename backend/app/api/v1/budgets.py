from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_session
from app.models.user import User
from app.schemas.budgets import (
    BudgetItem,
    BudgetResponse,
    BudgetSuggestionsResponse,
    BudgetUpsert,
)
from app.services.budgets import BudgetService

router = APIRouter(prefix="/budgets", tags=["Budgets"])


def get_service(session: AsyncSession = Depends(get_session)) -> BudgetService:
    return BudgetService(session)


@router.get("", response_model=BudgetResponse)
async def list_budgets(
    month: str | None = None,
    user: User = Depends(get_current_user),
    service: BudgetService = Depends(get_service),
) -> BudgetResponse:
    return await service.month_view(user, month)


@router.get("/suggestions", response_model=BudgetSuggestionsResponse)
async def budget_suggestions(
    month: str | None = None,
    user: User = Depends(get_current_user),
    service: BudgetService = Depends(get_service),
) -> BudgetSuggestionsResponse:
    return await service.suggestions(user, month)


@router.post("", response_model=BudgetItem)
async def upsert_budget(
    payload: BudgetUpsert,
    response: Response,
    user: User = Depends(get_current_user),
    service: BudgetService = Depends(get_service),
) -> BudgetItem:
    item, created = await service.upsert(user, payload)
    response.status_code = status.HTTP_201_CREATED if created else status.HTTP_200_OK
    return item


@router.delete("/{budget_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_budget(
    budget_id: UUID,
    user: User = Depends(get_current_user),
    service: BudgetService = Depends(get_service),
) -> None:
    await service.delete(user, budget_id)
