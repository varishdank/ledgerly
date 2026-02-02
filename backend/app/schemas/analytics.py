from __future__ import annotations

from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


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
    by_category: list[CategorySpend]
    generated_at: datetime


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
    generated_at: datetime
