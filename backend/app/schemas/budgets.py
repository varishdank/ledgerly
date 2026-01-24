from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.accounts import MINOR_LIMIT

MONTH_PATTERN = r"^\d{4}-(0[1-9]|1[0-2])$"


class BudgetUpsert(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category_id: UUID
    month: str = Field(pattern=MONTH_PATTERN)
    limit_minor: int = Field(ge=1, le=MINOR_LIMIT)


class BudgetItem(BaseModel):
    id: UUID
    category_id: UUID
    category_name: str
    category_color: str | None
    is_archived: bool
    limit_minor: int
    spent_minor: int
    remaining_minor: int
    used_pct: float
    overspent: bool


class BudgetSummary(BaseModel):
    budgeted_minor: int
    spent_minor: int
    remaining_minor: int


class BudgetResponse(BaseModel):
    month: str
    currency: str
    summary: BudgetSummary
    items: list[BudgetItem]
    generated_at: datetime


class BudgetSuggestion(BaseModel):
    category_id: UUID
    name: str
    average_minor: int
    suggested_limit_minor: int
    months_considered: int


class BudgetSuggestionsResponse(BaseModel):
    month: str
    items: list[BudgetSuggestion]
