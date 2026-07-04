from __future__ import annotations

import calendar
from datetime import date
from typing import Any

from httpx import AsyncClient

from app.core.time import add_months
from tests.helpers import TODAY, category_by_name, create_account, create_transaction

TODAY_DATE = date.fromisoformat(TODAY)
CURRENT_MONTH = TODAY_DATE.replace(day=1)
PREVIOUS_MONTH = add_months(CURRENT_MONTH, -1)


async def _seed(
    client: AsyncClient, bearer: dict[str, str]
) -> tuple[dict[str, Any], dict[str, Any]]:
    account = await create_account(client, bearer, opening_balance_minor=100_000)
    groceries = await category_by_name(client, bearer, "Groceries")
    salary = await category_by_name(client, bearer, "Salary")

    await create_transaction(
        client,
        bearer,
        account["id"],
        groceries["id"],
        amount_minor=25_000,
        description="This month groceries",
    )
    await create_transaction(
        client,
        bearer,
        account["id"],
        salary["id"],
        amount_minor=500_000,
        description="Paycheck",
    )
    await create_transaction(
        client,
        bearer,
        account["id"],
        groceries["id"],
        amount_minor=10_000,
        description="Last month groceries",
        transaction_date=(PREVIOUS_MONTH.replace(day=5)).isoformat(),
    )
    return account, groceries


async def test_dashboard_kpis_and_breakdown(client: AsyncClient, bearer: dict[str, str]) -> None:
    account, groceries = await _seed(client, bearer)

    response = await client.get("/api/v1/analytics/dashboard", headers=bearer)

    assert response.status_code == 200
    body = response.json()
    assert body["month"] == CURRENT_MONTH.strftime("%Y-%m")
    assert body["currency"] == "USD"
    assert body["period"] == {
        "from": CURRENT_MONTH.isoformat(),
        "to": add_months(CURRENT_MONTH, 1).isoformat(),
    }
    assert body["kpis"]["income_minor"] == 500_000
    assert body["kpis"]["expense_minor"] == 25_000
    assert body["kpis"]["net_minor"] == 475_000
    assert body["kpis"]["savings_rate"] == 0.95
    assert body["kpis"]["transaction_count"] == 2
    assert body["kpis"]["deltas"]["expense_pct"] == 1.5
    assert body["kpis"]["deltas"]["income_pct"] is None
    assert body["kpis"]["deltas"]["savings_rate_pp"] is None

    assert len(body["cashflow"]) == 12
    assert body["cashflow"][-1]["month"] == CURRENT_MONTH.strftime("%Y-%m")
    assert body["cashflow"][-1] == {
        "month": CURRENT_MONTH.strftime("%Y-%m"),
        "income_minor": 500_000,
        "expense_minor": 25_000,
        "net_minor": 475_000,
    }
    assert body["cashflow"][-2]["expense_minor"] == 10_000

    assert len(body["by_category"]) == 1
    category = body["by_category"][0]
    assert category["category_id"] == groceries["id"]
    assert category["name"] == "Groceries"
    assert category["spent_minor"] == 25_000
    assert category["share"] == 1.0
    assert category["transaction_count"] == 1
    assert category["average_minor"] == 25_000

    balance = await client.get(f"/api/v1/accounts/{account['id']}", headers=bearer)
    assert balance.json()["balance_minor"] == 565_000


async def test_dashboard_accepts_a_month_and_handles_zero_income(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    await _seed(client, bearer)

    response = await client.get(
        "/api/v1/analytics/dashboard",
        params={"month": PREVIOUS_MONTH.strftime("%Y-%m")},
        headers=bearer,
    )

    assert response.status_code == 200
    body = response.json()
    assert body["kpis"]["income_minor"] == 0
    assert body["kpis"]["expense_minor"] == 10_000
    assert body["kpis"]["net_minor"] == -10_000
    assert body["kpis"]["savings_rate"] is None
    assert body["cashflow"][-1]["month"] == PREVIOUS_MONTH.strftime("%Y-%m")


async def test_dashboard_rejects_malformed_month(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    response = await client.get(
        "/api/v1/analytics/dashboard", params={"month": "2026-13"}, headers=bearer
    )

    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == "month"


async def test_dashboard_spending_trend_aligns_current_and_previous_month(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    await _seed(client, bearer)

    response = await client.get("/api/v1/analytics/dashboard", headers=bearer)
    assert response.status_code == 200, response.text
    trend = response.json()["spending_trend"]

    days_in_month = calendar.monthrange(CURRENT_MONTH.year, CURRENT_MONTH.month)[1]
    assert [point["day"] for point in trend] == list(range(1, days_in_month + 1))
    by_day = {point["day"]: point for point in trend}

    # Previous month: £100 of groceries on the 5th, cumulative from then on.
    assert by_day[4]["previous_minor"] == 0
    assert by_day[5]["previous_minor"] == 10_000
    assert by_day[days_in_month]["previous_minor"] == 10_000

    # This month: £250 of groceries lands today; future days are null.
    assert by_day[TODAY_DATE.day]["current_minor"] == 25_000
    if TODAY_DATE.day < days_in_month:
        assert by_day[days_in_month]["current_minor"] is None
