from __future__ import annotations

from datetime import date, timedelta

from httpx import AsyncClient

from app.core.time import add_months
from tests.helpers import TODAY, category_by_name, create_account, create_transaction

TODAY_DATE = date.fromisoformat(TODAY)
MONTH_START = TODAY_DATE.replace(day=1)


async def _seed(client: AsyncClient, bearer: dict[str, str]) -> tuple[dict, dict, dict]:
    account = await create_account(client, bearer)
    groceries = await category_by_name(client, bearer, "Groceries")
    salary = await category_by_name(client, bearer, "Salary")
    await create_transaction(
        client,
        bearer,
        account["id"],
        groceries["id"],
        amount_minor=8421,
        description="This month groceries",
        transaction_date=TODAY,
    )
    await create_transaction(
        client,
        bearer,
        account["id"],
        salary["id"],
        amount_minor=620_000,
        description="This month salary",
        transaction_date=TODAY,
    )
    previous_month = add_months(MONTH_START, -1) + timedelta(days=9)
    await create_transaction(
        client,
        bearer,
        account["id"],
        groceries["id"],
        amount_minor=4210,
        description="Last month groceries",
        transaction_date=previous_month.isoformat(),
    )
    return account, groceries, salary


async def test_report_summarises_range_and_compares_previous_period(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    _, groceries, _ = await _seed(client, bearer)
    start = add_months(MONTH_START, -1)
    end = add_months(MONTH_START, 1)

    response = await client.get(
        "/api/v1/analytics/report",
        params={"date_from": start.isoformat(), "date_to": end.isoformat()},
        headers=bearer,
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["range"] == {"from": start.isoformat(), "to": end.isoformat()}
    expected_comp_from = (start - (end - start)).isoformat()
    assert body["comparison_range"] == {
        "from": expected_comp_from,
        "to": start.isoformat(),
    }
    summary = body["summary"]
    assert summary["income_minor"] == 620_000
    assert summary["expense_minor"] == 8421 + 4210
    assert summary["net_minor"] == 620_000 - (8421 + 4210)
    assert summary["transaction_count"] == 3
    assert summary["expense_transaction_count"] == 2
    assert summary["average_expense_minor"] == (8421 + 4210) // 2
    assert summary["savings_rate"] is not None

    assert [point["month"] for point in body["series"]] == [
        start.strftime("%Y-%m"),
        MONTH_START.strftime("%Y-%m"),
    ]
    assert body["series"][0]["expense_minor"] == 4210
    assert body["series"][1]["income_minor"] == 620_000

    [row] = [r for r in body["by_category"] if r["category_id"] == groceries["id"]]
    assert row["current_minor"] == 8421 + 4210
    assert row["previous_minor"] == 0
    assert row["delta_minor"] == 8421 + 4210
    assert row["delta_pct"] is None
    assert row["transaction_count"] == 2
    assert row["average_minor"] == (8421 + 4210) // 2


async def test_report_previous_month_compare(client: AsyncClient, bearer: dict[str, str]) -> None:
    await _seed(client, bearer)
    end = add_months(MONTH_START, 1)

    response = await client.get(
        "/api/v1/analytics/report",
        params={
            "date_from": MONTH_START.isoformat(),
            "date_to": end.isoformat(),
            "compare": "previous_month",
        },
        headers=bearer,
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["comparison_range"] == {
        "from": add_months(MONTH_START, -1).isoformat(),
        "to": MONTH_START.isoformat(),
    }
    [row] = body["by_category"]
    assert row["current_minor"] == 8421
    assert row["previous_minor"] == 4210
    assert row["delta_minor"] == 4211
    assert row["delta_pct"] == round(4211 / 4210, 4)


async def test_report_compare_none_nulls_deltas(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    await _seed(client, bearer)
    end = add_months(MONTH_START, 1)

    response = await client.get(
        "/api/v1/analytics/report",
        params={
            "date_from": MONTH_START.isoformat(),
            "date_to": end.isoformat(),
            "compare": "none",
        },
        headers=bearer,
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["comparison_range"] is None
    [row] = body["by_category"]
    assert row["previous_minor"] is None
    assert row["delta_minor"] is None
    assert row["delta_pct"] is None


async def test_report_rejects_oversized_and_inverted_ranges(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    big = await client.get(
        "/api/v1/analytics/report",
        params={
            "date_from": "2025-01-01",
            "date_to": (date(2025, 1, 1) + timedelta(days=400)).isoformat(),
        },
        headers=bearer,
    )
    assert big.status_code == 422

    inverted = await client.get(
        "/api/v1/analytics/report",
        params={
            "date_from": (TODAY_DATE + timedelta(days=1)).isoformat(),
            "date_to": TODAY,
        },
        headers=bearer,
    )
    assert inverted.status_code == 422


async def test_report_previous_month_requires_whole_months(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    mid = MONTH_START + timedelta(days=9)
    response = await client.get(
        "/api/v1/analytics/report",
        params={
            "date_from": mid.isoformat(),
            "date_to": add_months(MONTH_START, 1).isoformat(),
            "compare": "previous_month",
        },
        headers=bearer,
    )

    assert response.status_code == 422


async def test_report_series_zero_fills_empty_months(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    await _seed(client, bearer)
    start = add_months(MONTH_START, -3)
    end = add_months(MONTH_START, 1)

    response = await client.get(
        "/api/v1/analytics/report",
        params={"date_from": start.isoformat(), "date_to": end.isoformat()},
        headers=bearer,
    )

    assert response.status_code == 200, response.text
    series = response.json()["series"]
    assert len(series) == 4
    assert series[0]["income_minor"] == 0
    assert series[0]["expense_minor"] == 0
    assert series[0]["net_minor"] == 0
    assert series[-1]["income_minor"] == 620_000


async def test_report_filters_by_kind_and_account(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    account, _, _ = await _seed(client, bearer)
    end = add_months(MONTH_START, 1)

    by_kind = await client.get(
        "/api/v1/analytics/report",
        params={
            "date_from": MONTH_START.isoformat(),
            "date_to": end.isoformat(),
            "kind": "income",
        },
        headers=bearer,
    )
    assert by_kind.status_code == 200
    body = by_kind.json()
    assert body["summary"]["income_minor"] == 620_000
    assert body["summary"]["expense_minor"] == 0
    # Income mode breaks down income categories, with share of income.
    [income_row] = body["by_category"]
    assert income_row["name"] == "Salary"
    assert income_row["current_minor"] == 620_000
    assert income_row["share"] == 1.0

    other_account = await create_account(client, bearer, name="Second")
    by_account = await client.get(
        "/api/v1/analytics/report",
        params={
            "date_from": MONTH_START.isoformat(),
            "date_to": end.isoformat(),
            "account_id": other_account["id"],
        },
        headers=bearer,
    )
    assert by_account.json()["summary"]["transaction_count"] == 0
    assert account["id"] != other_account["id"]


async def test_report_top_transactions_are_biggest_first(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    await _seed(client, bearer)
    end = add_months(MONTH_START, 1)

    response = await client.get(
        "/api/v1/analytics/report",
        params={"date_from": MONTH_START.isoformat(), "date_to": end.isoformat()},
        headers=bearer,
    )

    assert response.status_code == 200, response.text
    top = response.json()["top_transactions"]
    assert [t["description"] for t in top] == ["This month salary", "This month groceries"]
    assert top[0]["amount_minor"] == 620_000
    assert top[0]["kind"] == "income"
    assert top[0]["category_name"] == "Salary"
    assert top[0]["account_name"] == "Everyday Checking"
