from __future__ import annotations

from datetime import date

from httpx import AsyncClient

from app.core.time import add_months
from tests.conftest import registration_payload
from tests.helpers import TODAY, category_by_name, create_account, create_transaction

MONTH_START = date.fromisoformat(TODAY).replace(day=1)
MONTH = MONTH_START.strftime("%Y-%m")


async def _upsert(
    client: AsyncClient,
    bearer: dict[str, str],
    category_id: str,
    **overrides: object,
):
    payload: dict[str, object] = {
        "category_id": category_id,
        "month": MONTH,
        "limit_minor": 90_000,
    }
    payload.update(overrides)
    return await client.post("/api/v1/budgets", json=payload, headers=bearer)


async def test_budget_progress_tracks_month_spend(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    account = await create_account(client, bearer)
    groceries = await category_by_name(client, bearer, "Groceries")
    await create_transaction(
        client,
        bearer,
        account["id"],
        groceries["id"],
        amount_minor=84_210,
        description="Whole Foods",
    )

    created = await _upsert(client, bearer, groceries["id"])
    assert created.status_code == 201, created.text
    budget = created.json()
    assert budget["spent_minor"] == 84_210
    assert budget["remaining_minor"] == 5_790
    assert budget["used_pct"] == 0.9357
    assert budget["overspent"] is False

    view = await client.get("/api/v1/budgets", params={"month": MONTH}, headers=bearer)
    assert view.status_code == 200
    body = view.json()
    assert body["summary"] == {
        "budgeted_minor": 90_000,
        "spent_minor": 84_210,
        "remaining_minor": 5_790,
    }
    [item] = body["items"]
    assert item["category_name"] == "Groceries"


async def test_budget_upsert_updates_the_same_month_category(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    groceries = await category_by_name(client, bearer, "Groceries")

    first = await _upsert(client, bearer, groceries["id"], limit_minor=50_000)
    second = await _upsert(client, bearer, groceries["id"], limit_minor=70_000)

    assert first.status_code == 201
    assert second.status_code == 200
    view = await client.get("/api/v1/budgets", params={"month": MONTH}, headers=bearer)
    [item] = view.json()["items"]
    assert item["limit_minor"] == 70_000


async def test_budget_overspend_and_soft_delete_exclusion(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    account = await create_account(client, bearer)
    dining = await category_by_name(client, bearer, "Dining")
    transaction = await create_transaction(
        client, bearer, account["id"], dining["id"], amount_minor=60_000
    )
    await client.delete(f"/api/v1/transactions/{transaction['id']}", headers=bearer)

    created = await _upsert(client, bearer, dining["id"], limit_minor=50_000)
    budget = created.json()
    assert budget["spent_minor"] == 0
    assert budget["overspent"] is False

    live = await create_transaction(
        client, bearer, account["id"], dining["id"], amount_minor=61_200
    )
    assert live["kind"] == "expense"

    view = await client.get("/api/v1/budgets", params={"month": MONTH}, headers=bearer)
    [item] = view.json()["items"]
    assert item["spent_minor"] == 61_200
    assert item["remaining_minor"] == -11_200
    assert item["overspent"] is True


async def test_income_categories_cannot_be_budgeted(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    salary = await category_by_name(client, bearer, "Salary")

    response = await _upsert(client, bearer, salary["id"])

    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == "category_id"


async def test_budgets_are_tenant_scoped(client: AsyncClient, bearer: dict[str, str]) -> None:
    groceries = await category_by_name(client, bearer, "Groceries")
    other = await client.post(
        "/api/v1/auth/register",
        json=registration_payload(email="other@example.com"),
    )
    other_bearer = {"Authorization": f"Bearer {other.json()['access_token']}"}

    response = await _upsert(client, other_bearer, groceries["id"])

    assert response.status_code == 404


async def test_budget_suggestions_average_three_full_months(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    account = await create_account(client, bearer)
    groceries = await category_by_name(client, bearer, "Groceries")
    two_months_ago = add_months(MONTH_START, -2)
    one_month_ago = add_months(MONTH_START, -1)
    await create_transaction(
        client,
        bearer,
        account["id"],
        groceries["id"],
        amount_minor=1_010,
        transaction_date=two_months_ago.isoformat(),
    )
    await create_transaction(
        client,
        bearer,
        account["id"],
        groceries["id"],
        amount_minor=2_020,
        transaction_date=one_month_ago.isoformat(),
    )

    response = await client.get(
        "/api/v1/budgets/suggestions", params={"month": MONTH}, headers=bearer
    )

    assert response.status_code == 200
    body = response.json()
    assert body["month"] == MONTH
    suggestion = next(item for item in body["items"] if item["name"] == "Groceries")
    assert suggestion["average_minor"] == 1_010
    assert suggestion["suggested_limit_minor"] == 1_100
    assert suggestion["months_considered"] == 3


async def test_delete_budget(client: AsyncClient, bearer: dict[str, str]) -> None:
    groceries = await category_by_name(client, bearer, "Groceries")
    budget = (await _upsert(client, bearer, groceries["id"])).json()

    deleted = await client.delete(f"/api/v1/budgets/{budget['id']}", headers=bearer)

    assert deleted.status_code == 204
    view = await client.get("/api/v1/budgets", params={"month": MONTH}, headers=bearer)
    assert view.json()["items"] == []


async def test_archived_category_keeps_historical_budget(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    groceries = await category_by_name(client, bearer, "Groceries")
    await _upsert(client, bearer, groceries["id"])
    archived = await client.post(f"/api/v1/categories/{groceries['id']}/archive", headers=bearer)
    assert archived.status_code == 200

    view = await client.get("/api/v1/budgets", params={"month": MONTH}, headers=bearer)

    [item] = view.json()["items"]
    assert item["is_archived"] is True
    assert item["limit_minor"] == 90_000


async def test_invalid_month_is_rejected(client: AsyncClient, bearer: dict[str, str]) -> None:
    response = await client.get("/api/v1/budgets", params={"month": "2026-13"}, headers=bearer)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
