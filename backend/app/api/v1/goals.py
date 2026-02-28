from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_session
from app.models.user import User
from app.schemas.goals import (
    ContributionCreate,
    ContributionDeleteResponse,
    ContributionRead,
    ContributionUpdate,
    GoalCreate,
    GoalDetail,
    GoalRead,
    GoalUpdate,
)
from app.services.goals import GoalService

router = APIRouter(prefix="/goals", tags=["Goals"])


def get_service(session: AsyncSession = Depends(get_session)) -> GoalService:
    return GoalService(session)


@router.get("", response_model=list[GoalRead])
async def list_goals(
    include_archived: bool = False,
    user: User = Depends(get_current_user),
    service: GoalService = Depends(get_service),
) -> list[GoalRead]:
    return await service.list(user, include_archived=include_archived)


@router.post("", response_model=GoalDetail, status_code=status.HTTP_201_CREATED)
async def create_goal(
    payload: GoalCreate,
    user: User = Depends(get_current_user),
    service: GoalService = Depends(get_service),
) -> GoalDetail:
    return await service.create(user, payload)


@router.get("/{goal_id}", response_model=GoalDetail)
async def read_goal(
    goal_id: UUID,
    user: User = Depends(get_current_user),
    service: GoalService = Depends(get_service),
) -> GoalDetail:
    return await service.detail(user, goal_id)


@router.patch("/{goal_id}", response_model=GoalDetail)
async def update_goal(
    goal_id: UUID,
    payload: GoalUpdate,
    user: User = Depends(get_current_user),
    service: GoalService = Depends(get_service),
) -> GoalDetail:
    return await service.update(user, goal_id, payload)


@router.post("/{goal_id}/reminder/dismiss", response_model=GoalDetail)
async def dismiss_goal_reminder(
    goal_id: UUID,
    user: User = Depends(get_current_user),
    service: GoalService = Depends(get_service),
) -> GoalDetail:
    return await service.dismiss_reminder(user, goal_id)


@router.post("/{goal_id}/archive", response_model=GoalDetail)
async def archive_goal(
    goal_id: UUID,
    user: User = Depends(get_current_user),
    service: GoalService = Depends(get_service),
) -> GoalDetail:
    return await service.archive(user, goal_id)


@router.delete("/{goal_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_goal(
    goal_id: UUID,
    user: User = Depends(get_current_user),
    service: GoalService = Depends(get_service),
) -> None:
    await service.delete(user, goal_id)


@router.post(
    "/{goal_id}/contributions",
    response_model=ContributionRead,
    status_code=status.HTTP_201_CREATED,
)
async def add_contribution(
    goal_id: UUID,
    payload: ContributionCreate,
    user: User = Depends(get_current_user),
    service: GoalService = Depends(get_service),
) -> ContributionRead:
    return await service.add_contribution(user, goal_id, payload)


@router.patch("/{goal_id}/contributions/{contribution_id}", response_model=ContributionRead)
async def update_contribution(
    goal_id: UUID,
    contribution_id: UUID,
    payload: ContributionUpdate,
    user: User = Depends(get_current_user),
    service: GoalService = Depends(get_service),
) -> ContributionRead:
    return await service.update_contribution(user, goal_id, contribution_id, payload)


@router.delete(
    "/{goal_id}/contributions/{contribution_id}",
    response_model=ContributionDeleteResponse,
)
async def delete_contribution(
    goal_id: UUID,
    contribution_id: UUID,
    user: User = Depends(get_current_user),
    service: GoalService = Depends(get_service),
) -> ContributionDeleteResponse:
    return await service.delete_contribution(user, goal_id, contribution_id)
