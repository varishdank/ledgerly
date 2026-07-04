from __future__ import annotations

import calendar
import copy
from datetime import UTC, date, datetime, timedelta
from typing import Literal

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Unprocessable
from app.core.time import add_months, current_month, parse_month, user_today
from app.models.enums import CategoryKind
from app.models.user import User
from app.repositories.analytics import AnalyticsRepository
from app.repositories.transactions import TransactionFilters
from app.schemas.analytics import (
    CashflowPoint,
    CategorySpend,
    DashboardDeltas,
    DashboardKpis,
    DashboardPeriod,
    DashboardResponse,
    ReportCategory,
    ReportRange,
    ReportResponse,
    ReportSeriesPoint,
    ReportSummary,
    SpendingTrendPoint,
    TopTransaction,
)

CompareMode = Literal["previous_period", "previous_month", "none"]
MAX_REPORT_DAYS = 366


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

        current_daily = await self.analytics.daily_spending(user.id, month_start, period_end)
        previous_daily = await self.analytics.daily_spending(user.id, previous_start, month_start)
        spending_trend = self._spending_trend(user, month_start, current_daily, previous_daily)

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
            spending_trend=spending_trend,
            by_category=by_category,
            generated_at=datetime.now(UTC),
        )

    @staticmethod
    def _spending_trend(
        user: User,
        month_start: date,
        current_daily: dict[date, int],
        previous_daily: dict[date, int],
    ) -> list[SpendingTrendPoint]:
        """Cumulative daily spending, this month vs previous month aligned by day-of-month.

        Covers the whole current month (e.g. through the 31st); days after
        today carry ``current_minor=None`` so the line stops at today
        instead of forecasting a flat future. A shorter previous month
        holds its final cumulative total for the remaining days.
        """
        today = user_today(user.timezone)
        days_in_month = calendar.monthrange(month_start.year, month_start.month)[1]
        previous_start = add_months(month_start, -1)
        days_in_previous = calendar.monthrange(previous_start.year, previous_start.month)[1]

        points: list[SpendingTrendPoint] = []
        current_total = 0
        previous_total = 0
        for day in range(1, days_in_month + 1):
            current_date = date(month_start.year, month_start.month, day)
            current_value: int | None = None
            if current_date <= today:
                current_total += current_daily.get(current_date, 0)
                current_value = current_total
            if day <= days_in_previous:
                previous_date = date(previous_start.year, previous_start.month, day)
                previous_total += previous_daily.get(previous_date, 0)
            points.append(
                SpendingTrendPoint(
                    day=day, current_minor=current_value, previous_minor=previous_total
                )
            )
        return points

    async def report(
        self,
        user: User,
        filters: TransactionFilters,
        *,
        compare: CompareMode = "previous_period",
    ) -> ReportResponse:
        start = filters.date_from
        end = filters.date_to
        if start >= end:
            raise Unprocessable(
                "The end date must be after the start date.",
                details=[
                    {
                        "field": "date_to",
                        "code": "range",
                        "message": "Choose an end date after the start date.",
                    }
                ],
            )
        if (end - start).days > MAX_REPORT_DAYS:
            raise Unprocessable(
                f"Reports cover at most {MAX_REPORT_DAYS} days.",
                details=[
                    {
                        "field": "date_to",
                        "code": "range_too_large",
                        "message": "Narrow the date range to 366 days or fewer.",
                    }
                ],
            )

        comparison_range: tuple[date, date] | None = None
        # "previous period" = an equal-length window immediately before the
        # range; "previous month" only makes sense for whole-month ranges.
        if compare == "previous_period":
            span = end - start
            comparison_range = (start - span, start)
        elif compare == "previous_month":
            if start.day != 1 or end.day != 1:
                raise Unprocessable(
                    "Previous-month comparison requires whole calendar months.",
                    details=[
                        {
                            "field": "compare",
                            "code": "invalid_comparison",
                            "message": "Pick a range that starts and ends on the first of a month.",
                        }
                    ],
                )
            months = (end.year - start.year) * 12 + (end.month - start.month)
            comparison_range = (add_months(start, -months), start)

        summary = await self.analytics.filtered_summary(user.id, filters)
        monthly = await self.analytics.filtered_monthly(user.id, filters)

        series: list[ReportSeriesPoint] = []
        # Zero-fill months with no activity so charts don't skip gaps.
        cursor = date(start.year, start.month, 1)
        last_day = end - timedelta(days=1)
        last_month = date(last_day.year, last_day.month, 1)
        while cursor <= last_month:
            key = cursor.strftime("%Y-%m")
            income, expense = monthly.get(key, (0, 0))
            series.append(
                ReportSeriesPoint(
                    month=key,
                    income_minor=income,
                    expense_minor=expense,
                    net_minor=income - expense,
                )
            )
            cursor = add_months(cursor, 1)

        previous_spend: dict[object, int] = {}
        if comparison_range is not None:
            comp_from, comp_to = comparison_range
            previous_filters = copy.copy(filters)
            previous_filters.date_from = comp_from
            previous_filters.date_to = comp_to
            previous_rows = await self.analytics.filtered_category_spend(user.id, previous_filters)
            previous_spend = {row.category_id: row.spent_minor for row in previous_rows}

        current_rows = await self.analytics.filtered_category_spend(user.id, filters)
        # Shares are of the filtered kind's total (income share in income mode).
        kind_total = (
            summary.income_minor if filters.kind == CategoryKind.INCOME else summary.expense_minor
        )
        by_category: list[ReportCategory] = []
        for row in current_rows:
            share = round(row.spent_minor / kind_total, 4) if kind_total else 0.0
            if comparison_range is None:
                previous_minor: int | None = None
                delta_minor: int | None = None
                delta_pct: float | None = None
            else:
                previous_minor = previous_spend.get(row.category_id, 0)
                delta_minor = row.spent_minor - previous_minor
                delta_pct = _pct(row.spent_minor, previous_minor)
            by_category.append(
                ReportCategory(
                    category_id=row.category_id,
                    name=row.name,
                    color=row.color,
                    is_archived=row.is_archived,
                    current_minor=row.spent_minor,
                    previous_minor=previous_minor,
                    delta_minor=delta_minor,
                    delta_pct=delta_pct,
                    share=share,
                    transaction_count=row.transaction_count,
                    average_minor=row.spent_minor // row.transaction_count
                    if row.transaction_count
                    else 0,
                )
            )

        return ReportResponse(
            range=ReportRange(from_=start, to=end),
            comparison_range=(
                ReportRange(from_=comparison_range[0], to=comparison_range[1])
                if comparison_range is not None
                else None
            ),
            currency=user.base_currency,
            summary=ReportSummary(
                income_minor=summary.income_minor,
                expense_minor=summary.expense_minor,
                net_minor=summary.income_minor - summary.expense_minor,
                savings_rate=_savings_rate(summary.income_minor, summary.expense_minor),
                transaction_count=summary.transaction_count,
                expense_transaction_count=summary.expense_transaction_count,
                income_transaction_count=summary.income_transaction_count,
                average_expense_minor=summary.expense_minor // summary.expense_transaction_count
                if summary.expense_transaction_count
                else 0,
            ),
            series=series,
            by_category=by_category,
            top_transactions=[
                TopTransaction(
                    id=row.transaction.id,
                    transaction_date=row.transaction.transaction_date,
                    description=row.transaction.description,
                    amount_minor=row.transaction.amount_minor,
                    kind=row.transaction.kind,
                    category_name=row.category_name,
                    account_name=row.account_name,
                )
                for row in await self.analytics.top_transactions(user.id, filters)
            ],
            generated_at=datetime.now(UTC),
        )
