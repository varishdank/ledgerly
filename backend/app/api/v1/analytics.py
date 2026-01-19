from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_session
from app.models.user import User
from app.schemas.analytics import DashboardResponse
from app.services.analytics import AnalyticsService

router = APIRouter(prefix="/analytics", tags=["Analytics"])


def get_service(session: AsyncSession = Depends(get_session)) -> AnalyticsService:
    return AnalyticsService(session)


@router.get("/dashboard", response_model=DashboardResponse)
async def dashboard(
    month: str | None = None,
    user: User = Depends(get_current_user),
    service: AnalyticsService = Depends(get_service),
) -> DashboardResponse:
    return await service.dashboard(user, month)
