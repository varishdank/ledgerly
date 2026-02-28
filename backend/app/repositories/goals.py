from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any
from uuid import UUID

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import GoalCadence, GoalStatus
from app.models.planning import GoalContribution, SavingsGoal


@dataclass(slots=True)
class GoalAggregate:
    goal: SavingsGoal
    contributed_minor: int
    contribution_count: int
    last_contribution_on: date | None = None


class GoalRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def _aggregate_query(self, user_id: UUID) -> Any:
        contributed = func.coalesce(func.sum(GoalContribution.amount_minor), 0)
        count = func.count(GoalContribution.id)
        last_on = func.max(GoalContribution.contributed_on)
        return (
            select(
                SavingsGoal,
                contributed.label("contributed"),
                count.label("count"),
                last_on.label("last_on"),
            )
            .outerjoin(
                GoalContribution,
                and_(
                    GoalContribution.goal_id == SavingsGoal.id,
                    GoalContribution.user_id == SavingsGoal.user_id,
                    GoalContribution.deleted_at.is_(None),
                ),
            )
            .where(SavingsGoal.user_id == user_id)
            .group_by(SavingsGoal.id)
        )

    async def list_with_progress(
        self, user_id: UUID, *, include_archived: bool = False
    ) -> list[GoalAggregate]:
        stmt = self._aggregate_query(user_id).order_by(SavingsGoal.created_at.desc())
        if not include_archived:
            stmt = stmt.where(SavingsGoal.status != GoalStatus.ARCHIVED)
        rows = (await self.session.execute(stmt)).all()
        return [
            GoalAggregate(
                goal=goal,
                contributed_minor=int(total),
                contribution_count=int(count),
                last_contribution_on=last_on,
            )
            for goal, total, count, last_on in rows
        ]

    async def get_with_progress(self, user_id: UUID, goal_id: UUID) -> GoalAggregate | None:
        stmt = self._aggregate_query(user_id).where(SavingsGoal.id == goal_id)
        row = (await self.session.execute(stmt)).first()
        if row is None:
            return None
        goal, total, count, last_on = row
        return GoalAggregate(
            goal=goal,
            contributed_minor=int(total),
            contribution_count=int(count),
            last_contribution_on=last_on,
        )

    async def get(self, user_id: UUID, goal_id: UUID) -> SavingsGoal | None:
        stmt = select(SavingsGoal).where(SavingsGoal.id == goal_id, SavingsGoal.user_id == user_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def contributions_for(
        self, user_id: UUID, goal_id: UUID, *, limit: int = 50
    ) -> list[GoalContribution]:
        stmt = (
            select(GoalContribution)
            .where(
                GoalContribution.user_id == user_id,
                GoalContribution.goal_id == goal_id,
                GoalContribution.deleted_at.is_(None),
            )
            .order_by(
                GoalContribution.contributed_on.desc(),
                GoalContribution.created_at.desc(),
            )
            .limit(limit)
        )
        return list((await self.session.execute(stmt)).scalars())

    async def get_contribution(
        self, user_id: UUID, goal_id: UUID, contribution_id: UUID
    ) -> GoalContribution | None:
        stmt = select(GoalContribution).where(
            GoalContribution.id == contribution_id,
            GoalContribution.goal_id == goal_id,
            GoalContribution.user_id == user_id,
            GoalContribution.deleted_at.is_(None),
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def has_live_contributions(self, user_id: UUID, goal_id: UUID) -> bool:
        stmt = (
            select(func.count())
            .select_from(GoalContribution)
            .where(
                GoalContribution.user_id == user_id,
                GoalContribution.goal_id == goal_id,
                GoalContribution.deleted_at.is_(None),
            )
        )
        return bool(await self.session.scalar(stmt))

    async def create(
        self,
        *,
        user_id: UUID,
        name: str,
        target_minor: int,
        deadline: date | None,
        cadence: GoalCadence | None,
        note: str | None,
    ) -> SavingsGoal:
        goal = SavingsGoal(
            user_id=user_id,
            name=name,
            target_minor=target_minor,
            deadline=deadline,
            cadence=cadence,
            note=note,
        )
        self.session.add(goal)
        await self.session.flush()
        return goal

    async def create_contribution(
        self,
        *,
        user_id: UUID,
        goal_id: UUID,
        amount_minor: int,
        contributed_on: date,
        note: str | None,
    ) -> GoalContribution:
        contribution = GoalContribution(
            user_id=user_id,
            goal_id=goal_id,
            amount_minor=amount_minor,
            contributed_on=contributed_on,
            note=note,
        )
        self.session.add(contribution)
        await self.session.flush()
        return contribution

    async def delete(self, goal: SavingsGoal) -> None:
        await self.session.delete(goal)
