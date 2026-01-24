from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Conflict, NotFound, Unprocessable
from app.core.time import user_today
from app.models.enums import GoalStatus
from app.models.planning import GoalContribution, SavingsGoal
from app.models.user import User
from app.repositories.goals import GoalAggregate, GoalRepository
from app.schemas.goals import (
    ContributionCreate,
    ContributionDeleteResponse,
    ContributionRead,
    ContributionUpdate,
    GoalCreate,
    GoalDetail,
    GoalPace,
    GoalRead,
    GoalState,
    GoalUpdate,
)


class GoalService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.goals = GoalRepository(session)

    async def list(self, user: User, *, include_archived: bool = False) -> list[GoalRead]:
        aggregates = await self.goals.list_with_progress(user.id, include_archived=include_archived)
        return [GoalRead(**self._fields(user, aggregate)) for aggregate in aggregates]

    async def detail(self, user: User, goal_id: UUID) -> GoalDetail:
        aggregate = await self._aggregate(user, goal_id)
        contributions = await self.goals.contributions_for(user.id, goal_id)
        return GoalDetail(
            **self._fields(user, aggregate),
            contributions=[self._contribution_read(item) for item in contributions],
        )

    async def create(self, user: User, payload: GoalCreate) -> GoalDetail:
        goal = await self.goals.create(
            user_id=user.id,
            name=payload.name,
            target_minor=payload.target_minor,
            deadline=payload.deadline,
            note=payload.note,
        )
        await self.session.commit()
        return await self.detail(user, goal.id)

    async def update(self, user: User, goal_id: UUID, payload: GoalUpdate) -> GoalDetail:
        goal = await self._goal(user, goal_id)
        provided = payload.model_fields_set
        for name in ("name", "target_minor"):
            if name in provided and getattr(payload, name) is None:
                raise Unprocessable(
                    f"{name.replace('_', ' ').capitalize()} cannot be null.",
                    details=[
                        {
                            "field": name,
                            "code": "required",
                            "message": "This field cannot be null.",
                        }
                    ],
                )

        if payload.name is not None:
            goal.name = payload.name
        if payload.target_minor is not None:
            goal.target_minor = payload.target_minor
        if "deadline" in provided:
            goal.deadline = payload.deadline
        if "note" in provided:
            goal.note = payload.note
        goal.updated_at = datetime.now(UTC)
        await self.session.commit()
        return await self.detail(user, goal_id)

    async def archive(self, user: User, goal_id: UUID) -> GoalDetail:
        goal = await self._goal(user, goal_id)
        if goal.status != GoalStatus.ARCHIVED:
            goal.status = GoalStatus.ARCHIVED
            goal.updated_at = datetime.now(UTC)
            await self.session.commit()
        return await self.detail(user, goal_id)

    async def delete(self, user: User, goal_id: UUID) -> None:
        goal = await self._goal(user, goal_id)
        if await self.goals.has_live_contributions(user.id, goal_id):
            raise Conflict(
                "Delete this goal's contributions before removing it.",
                code="goal_has_contributions",
                details=[
                    {
                        "field": "contributions",
                        "code": "has_contributions",
                        "message": "Remove the contribution log first.",
                    }
                ],
            )
        await self.goals.delete(goal)
        await self.session.commit()

    async def add_contribution(
        self, user: User, goal_id: UUID, payload: ContributionCreate
    ) -> ContributionRead:
        goal = await self._goal(user, goal_id)
        if goal.status == GoalStatus.ARCHIVED:
            raise Unprocessable(
                "Archived goals cannot receive contributions.",
                details=[
                    {
                        "field": "goal_id",
                        "code": "archived",
                        "message": "Restore the goal before contributing.",
                    }
                ],
            )
        contribution = await self.goals.create_contribution(
            user_id=user.id,
            goal_id=goal.id,
            amount_minor=payload.amount_minor,
            contributed_on=payload.contributed_on,
            note=payload.note,
        )
        await self.session.commit()
        return self._contribution_read(contribution)

    async def update_contribution(
        self,
        user: User,
        goal_id: UUID,
        contribution_id: UUID,
        payload: ContributionUpdate,
    ) -> ContributionRead:
        await self._goal(user, goal_id)
        contribution = await self.goals.get_contribution(user.id, goal_id, contribution_id)
        if contribution is None:
            raise NotFound("Contribution not found.")

        provided = payload.model_fields_set
        for name in ("amount_minor", "contributed_on"):
            if name in provided and getattr(payload, name) is None:
                raise Unprocessable(
                    f"{name.replace('_', ' ').capitalize()} cannot be null.",
                    details=[
                        {
                            "field": name,
                            "code": "required",
                            "message": "This field cannot be null.",
                        }
                    ],
                )

        if payload.amount_minor is not None:
            contribution.amount_minor = payload.amount_minor
        if payload.contributed_on is not None:
            contribution.contributed_on = payload.contributed_on
        if "note" in provided:
            contribution.note = payload.note
        contribution.updated_at = datetime.now(UTC)
        await self.session.commit()
        return self._contribution_read(contribution)

    async def delete_contribution(
        self, user: User, goal_id: UUID, contribution_id: UUID
    ) -> ContributionDeleteResponse:
        await self._goal(user, goal_id)
        contribution = await self.goals.get_contribution(user.id, goal_id, contribution_id)
        if contribution is None:
            raise NotFound("Contribution not found.")
        deleted_at = contribution.deleted_at or datetime.now(UTC)
        if contribution.deleted_at is None:
            contribution.deleted_at = deleted_at
            contribution.updated_at = deleted_at
            await self.session.commit()
        return ContributionDeleteResponse(id=contribution.id, deleted_at=deleted_at)

    async def _goal(self, user: User, goal_id: UUID) -> SavingsGoal:
        goal = await self.goals.get(user.id, goal_id)
        if goal is None:
            raise NotFound("Goal not found.")
        return goal

    async def _aggregate(self, user: User, goal_id: UUID) -> GoalAggregate:
        aggregate = await self.goals.get_with_progress(user.id, goal_id)
        if aggregate is None:
            raise NotFound("Goal not found.")
        return aggregate

    def _fields(self, user: User, aggregate: GoalAggregate) -> dict[str, Any]:
        goal = aggregate.goal
        contributed = aggregate.contributed_minor
        target = goal.target_minor
        progress = round(min(1.0, contributed / target), 4)
        return {
            "id": goal.id,
            "name": goal.name,
            "target_minor": target,
            "contributed_minor": contributed,
            "remaining_minor": max(0, target - contributed),
            "progress": progress,
            "status": self._status(goal, contributed),
            "pace": self._pace(user, goal, contributed, target),
            "deadline": goal.deadline,
            "note": goal.note,
            "contribution_count": aggregate.contribution_count,
            "created_at": goal.created_at,
            "updated_at": goal.updated_at,
        }

    @staticmethod
    def _status(goal: SavingsGoal, contributed: int) -> GoalState:
        if goal.status == GoalStatus.ARCHIVED:
            return "archived"
        if contributed >= goal.target_minor:
            return "achieved"
        return "active"

    @staticmethod
    def _pace(user: User, goal: SavingsGoal, contributed: int, target: int) -> GoalPace:
        if contributed >= target:
            return "achieved"
        if goal.deadline is None:
            return "no_deadline"

        timezone = ZoneInfo(user.timezone)
        start = goal.created_at.astimezone(timezone).date()
        total_days = (goal.deadline - start).days
        if total_days <= 0:
            return "behind"

        elapsed_days = (user_today(user.timezone) - start).days
        elapsed_ratio = min(1.0, max(0.0, elapsed_days / total_days))
        return "on_track" if (contributed / target) >= elapsed_ratio else "behind"

    @staticmethod
    def _contribution_read(contribution: GoalContribution) -> ContributionRead:
        return ContributionRead(
            id=contribution.id,
            amount_minor=contribution.amount_minor,
            contributed_on=contribution.contributed_on,
            note=contribution.note,
            created_at=contribution.created_at,
        )


__all__ = ["GoalService"]
