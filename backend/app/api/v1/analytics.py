from __future__ import annotations

from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_session
from app.models.enums import CategoryKind
from app.models.user import User
from app.repositories.transactions import TransactionFilters
from app.schemas.analytics import (
    DashboardResponse,
    PresetCreate,
    PresetRead,
    ReportResponse,
)
from app.services.analytics import AnalyticsService
from app.services.presets import PresetService

router = APIRouter(prefix="/analytics", tags=["Analytics"])

CompareMode = Literal["previous_period", "previous_month", "none"]


def get_service(session: AsyncSession = Depends(get_session)) -> AnalyticsService:
    return AnalyticsService(session)


def get_preset_service(session: AsyncSession = Depends(get_session)) -> PresetService:
    return PresetService(session)


@router.get("/dashboard", response_model=DashboardResponse)
async def dashboard(
    month: str | None = None,
    user: User = Depends(get_current_user),
    service: AnalyticsService = Depends(get_service),
) -> DashboardResponse:
    return await service.dashboard(user, month)


@router.get("/report", response_model=ReportResponse)
async def report(
    date_from: date,
    date_to: date,
    compare: CompareMode = "previous_period",
    account_id: Annotated[list[UUID] | None, Query()] = None,
    category_id: Annotated[list[UUID] | None, Query()] = None,
    tag_id: Annotated[list[UUID] | None, Query()] = None,
    kind: CategoryKind | None = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    min_amount_minor: Annotated[int | None, Query(ge=0)] = None,
    max_amount_minor: Annotated[int | None, Query(ge=0)] = None,
    user: User = Depends(get_current_user),
    service: AnalyticsService = Depends(get_service),
) -> ReportResponse:
    filters = TransactionFilters(
        date_from=date_from,
        date_to=date_to,
        account_ids=account_id or [],
        category_ids=category_id or [],
        tag_ids=tag_id or [],
        kind=kind,
        query=q.strip() if q and q.strip() else None,
        min_amount_minor=min_amount_minor,
        max_amount_minor=max_amount_minor,
    )
    return await service.report(user, filters, compare=compare)


@router.get("/presets", response_model=list[PresetRead])
async def list_presets(
    user: User = Depends(get_current_user),
    service: PresetService = Depends(get_preset_service),
) -> list[PresetRead]:
    return await service.list(user)


@router.post("/presets", response_model=PresetRead, status_code=status.HTTP_201_CREATED)
async def create_preset(
    payload: PresetCreate,
    user: User = Depends(get_current_user),
    service: PresetService = Depends(get_preset_service),
) -> PresetRead:
    return await service.create(user, payload)


@router.delete("/presets/{preset_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_preset(
    preset_id: UUID,
    user: User = Depends(get_current_user),
    service: PresetService = Depends(get_preset_service),
) -> None:
    await service.delete(user, preset_id)
