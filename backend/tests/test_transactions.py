from __future__ import annotations

from datetime import date, timedelta

from httpx import AsyncClient

from tests.helpers import TODAY, category_by_name, create_account, create_transaction


async def test_create_derives_kind_from_the_category(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    account = await create_account(client, bearer)
    groceries = await category_by_name(client, bearer, "Groceries")

    transaction = await create_transaction(
        client,
        bearer,
        account["id"],
        groceries["id"],
        amount_minor=8421,
        description="Whole Foods Market",
        notes="Weekly shop",
    )

    assert transaction["kind"] == "expense"
    assert transaction["account"] == {
        "id": account["id"],
        "name": "Everyday Checking",
        "type": "checking",
    }
    assert transaction["category"]["name"] == "Groceries"
    assert transaction["notes"] == "Weekly shop"


async def test_future_dates_are_rejected(client: AsyncClient, bearer: dict[str, str]) -> None:
    account = await create_account(client, bearer)
    groceries = await category_by_name(client, bearer, "Groceries")
    tomorrow = (date.fromisoformat(TODAY) + timedelta(days=1)).isoformat()

    response = await client.post(
        "/api/v1/transactions",
        json={
            "account_id": account["id"],
            "category_id": groceries["id"],
            "amount_minor": 1000,
            "transaction_date": tomorrow,
            "description": "Time travel",
        },
        headers=bearer,
    )

    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == "transaction_date"


async def test_archived_records_cannot_be_used(client: AsyncClient, bearer: dict[str, str]) -> None:
    account = await create_account(client, bearer)
    groceries = await category_by_name(client, bearer, "Groceries")
    await client.post(f"/api/v1/categories/{groceries['id']}/archive", headers=bearer)

    response = await client.post(
        "/api/v1/transactions",
        json={
            "account_id": account["id"],
            "category_id": groceries["id"],
            "amount_minor": 1000,
            "transaction_date": TODAY,
            "description": "Archived category",
        },
        headers=bearer,
    )

    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["code"] == "archived"


async def test_more_than_ten_tags_is_rejected(client: AsyncClient, bearer: dict[str, str]) -> None:
    account = await create_account(client, bearer)
    groceries = await category_by_name(client, bearer, "Groceries")
    tag_ids = []
    for index in range(11):
        created = await client.post("/api/v1/tags", json={"name": f"tag-{index}"}, headers=bearer)
        tag_ids.append(created.json()["id"])

    response = await client.post(
        "/api/v1/transactions",
        json={
            "account_id": account["id"],
            "category_id": groceries["id"],
            "amount_minor": 1000,
            "transaction_date": TODAY,
            "description": "Too many tags",
            "tag_ids": tag_ids,
        },
        headers=bearer,
    )

    assert response.status_code == 422


async def test_list_reports_totals_for_the_whole_filtered_set(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    account = await create_account(client, bearer)
    groceries = await category_by_name(client, bearer, "Groceries")
    salary = await category_by_name(client, bearer, "Salary")

    await create_transaction(
        client, bearer, account["id"], groceries["id"], amount_minor=1000, description="Coffee shop"
    )
    await create_transaction(
        client,
        bearer,
        account["id"],
        groceries["id"],
        amount_minor=2000,
        description="Groceries run",
    )
    await create_transaction(
        client, bearer, account["id"], salary["id"], amount_minor=500_000, description="Paycheck"
    )

    response = await client.get("/api/v1/transactions", params={"page_size": 1}, headers=bearer)

    assert response.status_code == 200
    body = response.json()
    assert len(body["items"]) == 1
    assert body["meta"] == {"page": 1, "page_size": 1, "total": 3, "total_pages": 3}
    assert body["totals"] == {
        "count": 3,
        "income_minor": 500_000,
        "expense_minor": 3000,
        "net_minor": 497_000,
    }


async def test_list_filters(client: AsyncClient, bearer: dict[str, str]) -> None:
    checking = await create_account(client, bearer, name="Checking")
    savings = await create_account(client, bearer, name="Savings")
    groceries = await category_by_name(client, bearer, "Groceries")
    salary = await category_by_name(client, bearer, "Salary")

    await create_transaction(
        client,
        bearer,
        checking["id"],
        groceries["id"],
        amount_minor=1000,
        description="Coffee shop",
    )
    await create_transaction(
        client,
        bearer,
        savings["id"],
        groceries["id"],
        amount_minor=2000,
        description="Groceries run",
        notes="market",
    )
    await create_transaction(
        client, bearer, checking["id"], salary["id"], amount_minor=500_000, description="Paycheck"
    )

    by_query = await client.get("/api/v1/transactions", params={"q": "market"}, headers=bearer)
    by_amount = await client.get(
        "/api/v1/transactions", params={"min_amount_minor": 1500}, headers=bearer
    )
    by_kind = await client.get("/api/v1/transactions", params={"kind": "income"}, headers=bearer)
    by_account = await client.get(
        "/api/v1/transactions", params={"account_id": savings["id"]}, headers=bearer
    )

    assert [item["description"] for item in by_query.json()["items"]] == ["Groceries run"]
    assert by_amount.json()["totals"]["count"] == 2
    assert by_kind.json()["totals"]["count"] == 1
    assert [item["description"] for item in by_account.json()["items"]] == ["Groceries run"]


async def test_tag_filter_matches_any_selected_tag(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    account = await create_account(client, bearer)
    groceries = await category_by_name(client, bearer, "Groceries")
    trip = (await client.post("/api/v1/tags", json={"name": "trip"}, headers=bearer)).json()
    work = (await client.post("/api/v1/tags", json={"name": "work"}, headers=bearer)).json()

    tagged = await create_transaction(
        client, bearer, account["id"], groceries["id"], tag_ids=[trip["id"]]
    )
    await create_transaction(client, bearer, account["id"], groceries["id"], tag_ids=[work["id"]])

    response = await client.get(
        "/api/v1/transactions", params={"tag_id": trip["id"]}, headers=bearer
    )

    assert [item["id"] for item in response.json()["items"]] == [tagged["id"]]


async def test_update_recomputes_kind_and_replaces_tags(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    account = await create_account(client, bearer)
    groceries = await category_by_name(client, bearer, "Groceries")
    salary = await category_by_name(client, bearer, "Salary")
    old_tag = (await client.post("/api/v1/tags", json={"name": "old"}, headers=bearer)).json()
    new_tag = (await client.post("/api/v1/tags", json={"name": "new"}, headers=bearer)).json()
    transaction = await create_transaction(
        client,
        bearer,
        account["id"],
        groceries["id"],
        notes="note",
        tag_ids=[old_tag["id"]],
    )

    response = await client.patch(
        f"/api/v1/transactions/{transaction['id']}",
        json={
            "category_id": salary["id"],
            "notes": None,
            "tag_ids": [new_tag["id"]],
        },
        headers=bearer,
    )

    assert response.status_code == 200
    body = response.json()
    assert body["kind"] == "income"
    assert body["category"]["name"] == "Salary"
    assert body["notes"] is None
    assert [tag["name"] for tag in body["tags"]] == ["new"]


async def test_null_required_field_on_update_is_rejected(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    account = await create_account(client, bearer)
    groceries = await category_by_name(client, bearer, "Groceries")
    transaction = await create_transaction(client, bearer, account["id"], groceries["id"])

    response = await client.patch(
        f"/api/v1/transactions/{transaction['id']}",
        json={"amount_minor": None},
        headers=bearer,
    )

    assert response.status_code == 422


async def test_soft_delete_is_idempotent_and_restoreable(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    account = await create_account(client, bearer)
    groceries = await category_by_name(client, bearer, "Groceries")
    transaction = await create_transaction(client, bearer, account["id"], groceries["id"])

    first = await client.delete(f"/api/v1/transactions/{transaction['id']}", headers=bearer)
    second = await client.delete(f"/api/v1/transactions/{transaction['id']}", headers=bearer)

    assert first.status_code == 200
    assert first.json()["deleted_at"] == second.json()["deleted_at"]
    assert first.json()["undo_expires_at"]

    hidden = await client.get("/api/v1/transactions", headers=bearer)
    assert hidden.json()["items"] == []
    assert hidden.json()["totals"]["count"] == 0
    detail = await client.get(f"/api/v1/transactions/{transaction['id']}", headers=bearer)
    assert detail.status_code == 404

    restored = await client.post(
        f"/api/v1/transactions/{transaction['id']}/restore", headers=bearer
    )
    assert restored.status_code == 200
    assert restored.json()["id"] == transaction["id"]

    visible = await client.get("/api/v1/transactions", headers=bearer)
    assert visible.json()["totals"]["count"] == 1


async def test_transactions_are_scoped_to_the_owner(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    account = await create_account(client, bearer)
    groceries = await category_by_name(client, bearer, "Groceries")
    transaction = await create_transaction(client, bearer, account["id"], groceries["id"])
    other = await client.post(
        "/api/v1/auth/register",
        json={
            "display_name": "Other User",
            "email": "other@example.com",
            "password": "AnotherPass9",
        },
    )
    other_bearer = {"Authorization": f"Bearer {other.json()['access_token']}"}

    read = await client.get(f"/api/v1/transactions/{transaction['id']}", headers=other_bearer)
    create = await client.post(
        "/api/v1/transactions",
        json={
            "account_id": account["id"],
            "category_id": groceries["id"],
            "amount_minor": 1000,
            "transaction_date": TODAY,
            "description": "Trespassing",
        },
        headers=other_bearer,
    )

    assert read.status_code == 404
    assert create.status_code == 404
