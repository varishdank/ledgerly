from __future__ import annotations

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import GoalCadence
from app.schemas.accounts import MINOR_LIMIT

GoalState = Literal["active", "achieved", "archived"]
GoalPace = Literal["achieved", "on_track", "behind", "no_deadline"]


class GoalCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=80)
    target_minor: int = Field(ge=1, le=MINOR_LIMIT)
    deadline: date | None = None
    cadence: GoalCadence | None = None
    note: str | None = Field(default=None, max_length=500)


class GoalUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str | None = Field(default=None, min_length=1, max_length=80)
    target_minor: int | None = Field(default=None, ge=1, le=MINOR_LIMIT)
    deadline: date | None = None
    cadence: GoalCadence | None = None
    note: str | None = Field(default=None, max_length=500)


class ContributionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    amount_minor: int = Field(ge=1, le=MINOR_LIMIT)
    contributed_on: date
    note: str | None = Field(default=None, max_length=500)


class ContributionUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    amount_minor: int | None = Field(default=None, ge=1, le=MINOR_LIMIT)
    contributed_on: date | None = None
    note: str | None = Field(default=None, max_length=500)


class ContributionRead(BaseModel):
    id: UUID
    amount_minor: int
    contributed_on: date
    note: str | None
    created_at: datetime


class ContributionDeleteResponse(BaseModel):
    id: UUID
    deleted_at: datetime


class GoalRead(BaseModel):
    id: UUID
    name: str
    target_minor: int
    contributed_minor: int
    remaining_minor: int
    progress: float
    status: GoalState
    pace: GoalPace
    deadline: date | None
    cadence: GoalCadence | None
    suggested_contribution_minor: int | None
    reminder_due: bool
    last_contribution_on: date | None
    note: str | None
    contribution_count: int
    created_at: datetime
    updated_at: datetime


class GoalDetail(GoalRead):
    contributions: list[ContributionRead]
