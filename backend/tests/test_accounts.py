from __future__ import annotations

from httpx import AsyncClient

from tests.helpers import category_by_name, create_account, create_transaction


async def test_create_account_uses_the_user_currency(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    account = await create_account(
        client, bearer, name="Travel Card", type="credit_card", opening_balance_minor=-5000
    )

    assert account["currency"] == "USD"
    assert account["balance_minor"] == -5000
    assert account["is_archived"] is False


async def test_balance_adds_income_and_subtracts_expenses(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    account = await create_account(client, bearer, opening_balance_minor=100_000)
    groceries = await category_by_name(client, bearer, "Groceries")
    salary = await category_by_name(client, bearer, "Salary")

    await create_transaction(
        client,
        bearer,
        account["id"],
        groceries["id"],
        amount_minor=25_000,
        description="Weekly shop",
    )
    await create_transaction(
        client,
        bearer,
        account["id"],
        salary["id"],
        amount_minor=500_000,
        description="Paycheck",
    )

    response = await client.get("/api/v1/accounts", headers=bearer)

    assert response.status_code == 200
    [item] = response.json()
    assert item["balance_minor"] == 575_000


async def test_account_balances_ignore_soft_deleted_transactions(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    account = await create_account(client, bearer, opening_balance_minor=10_000)
    groceries = await category_by_name(client, bearer, "Groceries")
    transaction = await create_transaction(
        client, bearer, account["id"], groceries["id"], amount_minor=4000
    )

    delete = await client.delete(f"/api/v1/transactions/{transaction['id']}", headers=bearer)
    assert delete.status_code == 200

    detail = await client.get(f"/api/v1/accounts/{account['id']}", headers=bearer)
    assert detail.json()["balance_minor"] == 10_000


async def test_duplicate_active_account_name_is_rejected(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    await create_account(client, bearer, name="Main")

    response = await client.post(
        "/api/v1/accounts",
        json={"name": "main", "type": "cash"},
        headers=bearer,
    )

    assert response.status_code == 409


async def test_archived_account_name_can_be_reused_and_unarchive_conflicts(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    first = await create_account(client, bearer, name="Main")
    archive = await client.post(f"/api/v1/accounts/{first['id']}/archive", headers=bearer)
    assert archive.status_code == 200
    assert archive.json()["is_archived"] is True

    second = await create_account(client, bearer, name="Main")
    unarchive = await client.post(f"/api/v1/accounts/{first['id']}/unarchive", headers=bearer)

    assert unarchive.status_code == 409
    assert second["is_archived"] is False


async def test_update_account_fields(client: AsyncClient, bearer: dict[str, str]) -> None:
    account = await create_account(client, bearer)

    response = await client.patch(
        f"/api/v1/accounts/{account['id']}",
        json={"name": "Renamed", "type": "savings", "color": "#123ABC"},
        headers=bearer,
    )

    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "Renamed"
    assert body["type"] == "savings"
    assert body["color"] == "#123ABC"


async def test_delete_is_blocked_by_soft_deleted_transactions(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    account = await create_account(client, bearer)
    groceries = await category_by_name(client, bearer, "Groceries")
    transaction = await create_transaction(client, bearer, account["id"], groceries["id"])
    await client.delete(f"/api/v1/transactions/{transaction['id']}", headers=bearer)

    response = await client.delete(f"/api/v1/accounts/{account['id']}", headers=bearer)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "account_not_empty"


async def test_delete_empty_account(client: AsyncClient, bearer: dict[str, str]) -> None:
    account = await create_account(client, bearer)

    response = await client.delete(f"/api/v1/accounts/{account['id']}", headers=bearer)

    assert response.status_code == 204
    missing = await client.get(f"/api/v1/accounts/{account['id']}", headers=bearer)
    assert missing.status_code == 404


async def test_accounts_are_scoped_to_the_owner(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    account = await create_account(client, bearer)
    other = await client.post(
        "/api/v1/auth/register",
        json={
            "display_name": "Other User",
            "email": "other@example.com",
            "password": "AnotherPass9",
        },
    )
    other_bearer = {"Authorization": f"Bearer {other.json()['access_token']}"}

    read = await client.get(f"/api/v1/accounts/{account['id']}", headers=other_bearer)
    update = await client.patch(
        f"/api/v1/accounts/{account['id']}", json={"name": "Mine now"}, headers=other_bearer
    )

    assert read.status_code == 404
    assert update.status_code == 404


async def test_archived_accounts_are_hidden_by_default(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    account = await create_account(client, bearer)
    await client.post(f"/api/v1/accounts/{account['id']}/archive", headers=bearer)

    default = await client.get("/api/v1/accounts", headers=bearer)
    included = await client.get(
        "/api/v1/accounts", params={"include_archived": "true"}, headers=bearer
    )

    assert default.json() == []
    assert len(included.json()) == 1
