from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.time import add_months, current_month, parse_month
from app.models.user import User
from app.repositories.analytics import AnalyticsRepository
from app.schemas.analytics import (
    CashflowPoint,
    CategorySpend,
    DashboardDeltas,
    DashboardKpis,
    DashboardPeriod,
    DashboardResponse,
)


def _pct(current: int, previous: int) -> float | None:
    if previous == 0:
        return None
    return round((current - previous) / previous, 4)


def _savings_rate(income: int, expense: int) -> float | None:
    if income == 0:
        return None
    return round(max(0.0, min(1.0, (income - expense) / income)), 4)


class AnalyticsService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.analytics = AnalyticsRepository(session)

    async def dashboard(self, user: User, month: str | None) -> DashboardResponse:
        month_start = parse_month(month) if month else current_month(user.timezone)
        period_end = add_months(month_start, 1)
        previous_start = add_months(month_start, -1)

        current = await self.analytics.summary(user.id, month_start, period_end)
        previous = await self.analytics.summary(user.id, previous_start, month_start)

        cashflow_start = add_months(month_start, -11)
        monthly = await self.analytics.monthly_totals(user.id, cashflow_start, period_end)
        cashflow: list[CashflowPoint] = []
        for offset in range(12):
            point = add_months(cashflow_start, offset)
            key = point.strftime("%Y-%m")
            income, expense = monthly.get(key, (0, 0))
            cashflow.append(
                CashflowPoint(
                    month=key,
                    income_minor=income,
                    expense_minor=expense,
                    net_minor=income - expense,
                )
            )

        rows = await self.analytics.category_spend(user.id, month_start, period_end)
        by_category = [
            CategorySpend(
                category_id=row.category_id,
                name=row.name,
                color=row.color,
                is_archived=row.is_archived,
                spent_minor=row.spent_minor,
                share=round(row.spent_minor / current.expense_minor, 4)
                if current.expense_minor
                else 0.0,
                transaction_count=row.transaction_count,
                average_minor=row.spent_minor // row.transaction_count
                if row.transaction_count
                else 0,
            )
            for row in rows
        ]

        current_savings = _savings_rate(current.income_minor, current.expense_minor)
        previous_savings = _savings_rate(previous.income_minor, previous.expense_minor)
        deltas = DashboardDeltas(
            income_pct=_pct(current.income_minor, previous.income_minor),
            expense_pct=_pct(current.expense_minor, previous.expense_minor),
            net_pct=_pct(
                current.income_minor - current.expense_minor,
                previous.income_minor - previous.expense_minor,
            ),
            savings_rate_pp=round(current_savings - previous_savings, 4)
            if current_savings is not None and previous_savings is not None
            else None,
        )

        return DashboardResponse(
            month=month_start.strftime("%Y-%m"),
            currency=user.base_currency,
            period=DashboardPeriod(from_=month_start, to=period_end),
            kpis=DashboardKpis(
                income_minor=current.income_minor,
                expense_minor=current.expense_minor,
                net_minor=current.income_minor - current.expense_minor,
                savings_rate=current_savings,
                transaction_count=current.transaction_count,
                deltas=deltas,
            ),
            cashflow=cashflow,
            by_category=by_category,
            generated_at=datetime.now(UTC),
        )
