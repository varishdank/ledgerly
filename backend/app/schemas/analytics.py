from __future__ import annotations

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import CategoryKind


class DashboardPeriod(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    from_: date = Field(alias="from")
    to: date


class DashboardDeltas(BaseModel):
    income_pct: float | None
    expense_pct: float | None
    net_pct: float | None
    savings_rate_pp: float | None


class DashboardKpis(BaseModel):
    income_minor: int
    expense_minor: int
    net_minor: int
    savings_rate: float | None
    transaction_count: int
    deltas: DashboardDeltas


class CashflowPoint(BaseModel):
    month: str
    income_minor: int
    expense_minor: int
    net_minor: int


class CategorySpend(BaseModel):
    category_id: UUID
    name: str
    color: str | None
    is_archived: bool
    spent_minor: int
    share: float
    transaction_count: int
    average_minor: int


class DashboardResponse(BaseModel):
    month: str
    currency: str
    period: DashboardPeriod
    kpis: DashboardKpis
    cashflow: list[CashflowPoint]
    spending_trend: list[SpendingTrendPoint]
    by_category: list[CategorySpend]
    generated_at: datetime


class SpendingTrendPoint(BaseModel):
    """Cumulative spending by day-of-month, this month vs previous month."""

    day: int
    current_minor: int | None
    previous_minor: int


class ReportRange(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    from_: date = Field(alias="from")
    to: date


class ReportSummary(BaseModel):
    income_minor: int
    expense_minor: int
    net_minor: int
    savings_rate: float | None
    transaction_count: int
    expense_transaction_count: int
    income_transaction_count: int
    average_expense_minor: int


class ReportSeriesPoint(BaseModel):
    month: str
    income_minor: int
    expense_minor: int
    net_minor: int


class ReportCategory(BaseModel):
    category_id: UUID
    name: str
    color: str | None
    is_archived: bool
    current_minor: int
    previous_minor: int | None
    delta_minor: int | None
    delta_pct: float | None
    share: float
    transaction_count: int
    average_minor: int


class ReportResponse(BaseModel):
    range: ReportRange
    comparison_range: ReportRange | None
    currency: str
    summary: ReportSummary
    series: list[ReportSeriesPoint]
    by_category: list[ReportCategory]
    top_transactions: list[TopTransaction]
    generated_at: datetime


class TopTransaction(BaseModel):
    id: UUID
    transaction_date: date
    description: str
    amount_minor: int
    kind: CategoryKind
    category_name: str
    account_name: str


PresetName = Literal[
    "this-month",
    "last-month",
    "last-3",
    "last-6",
    "last-12",
    "ytd",
    "custom",
]


class PresetParams(BaseModel):
    """Analytics report parameters as saved in a preset (mirrors the query string)."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    preset: PresetName | None = None
    from_: date | None = Field(default=None, alias="from")
    to: date | None = None
    account_id: list[UUID] | None = None
    category_id: list[UUID] | None = None
    tag_id: list[UUID] | None = None
    kind: CategoryKind | None = None
    q: str | None = Field(default=None, max_length=100)


class PresetCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=80)
    params: PresetParams


class PresetRead(BaseModel):
    id: UUID
    name: str
    params: PresetParams
    created_at: datetime
    updated_at: datetime
