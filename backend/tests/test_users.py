from __future__ import annotations

from typing import Any

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import AccountType
from app.models.finance import Account
from tests.helpers import category_by_name, create_account, create_transaction


async def test_update_display_name(
    client: AsyncClient, registered: dict[str, Any], bearer: dict[str, str]
) -> None:
    response = await client.patch(
        "/api/v1/users/me", json={"display_name": "Maya C."}, headers=bearer
    )

    assert response.status_code == 200
    assert response.json()["display_name"] == "Maya C."


async def test_currency_change_is_allowed_before_financial_data(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    response = await client.patch("/api/v1/users/me", json={"base_currency": "EUR"}, headers=bearer)

    assert response.status_code == 200
    assert response.json()["base_currency"] == "EUR"


async def test_currency_change_is_locked_once_an_account_exists(
    client: AsyncClient,
    registered: dict[str, Any],
    bearer: dict[str, str],
    session: AsyncSession,
) -> None:
    user_id = registered["user"]["id"]
    session.add(
        Account(
            user_id=user_id,
            name="Everyday",
            type=AccountType.CHECKING,
            currency="USD",
        )
    )
    await session.commit()

    response = await client.patch("/api/v1/users/me", json={"base_currency": "EUR"}, headers=bearer)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "currency_locked"


async def test_change_password_keeps_current_session_and_revokes_others(
    client: AsyncClient, registered: dict[str, Any], bearer: dict[str, str]
) -> None:
    current_cookie = client.cookies.get("refresh_token")

    second = await client.post(
        "/api/v1/auth/login",
        json={"email": "maya@example.com", "password": "CorrectHorse9"},
    )
    other_cookie = second.cookies.get("refresh_token")
    assert other_cookie != current_cookie

    response = await client.post(
        "/api/v1/users/me/password",
        json={
            "current_password": "CorrectHorse9",
            "new_password": "BrandNewPass7",
        },
        headers={**bearer, "Cookie": f"refresh_token={current_cookie}"},
    )
    assert response.status_code == 204

    other_refresh = await client.post(
        "/api/v1/auth/refresh",
        headers={"Cookie": f"refresh_token={other_cookie}"},
    )
    current_refresh = await client.post(
        "/api/v1/auth/refresh",
        headers={"Cookie": f"refresh_token={current_cookie}"},
    )

    assert other_refresh.status_code == 401
    assert current_refresh.status_code == 200

    old_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "maya@example.com", "password": "CorrectHorse9"},
    )
    new_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "maya@example.com", "password": "BrandNewPass7"},
    )
    assert old_login.status_code == 401
    assert new_login.status_code == 200


async def test_change_password_rejects_wrong_current_password(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    response = await client.post(
        "/api/v1/users/me/password",
        json={
            "current_password": "NotMyPassword9",
            "new_password": "BrandNewPass7",
        },
        headers=bearer,
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_credentials"


async def test_delete_account_requires_the_password(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    response = await client.request(
        "DELETE", "/api/v1/users/me", json={"password": "WrongPassword9"}, headers=bearer
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_credentials"


async def test_delete_account_removes_the_user(
    client: AsyncClient, registered: dict[str, Any], bearer: dict[str, str]
) -> None:
    response = await client.request(
        "DELETE",
        "/api/v1/users/me",
        json={"password": "CorrectHorse9"},
        headers=bearer,
    )

    assert response.status_code == 204

    login = await client.post(
        "/api/v1/auth/login",
        json={"email": "maya@example.com", "password": "CorrectHorse9"},
    )
    assert login.status_code == 401


async def test_delete_account_with_accounts_and_transactions(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    """Regression: accounts_currency_fk blocked deleting users who had accounts."""
    account = await create_account(client, bearer)
    groceries = await category_by_name(client, bearer, "Groceries")
    await create_transaction(client, bearer, account["id"], groceries["id"])

    response = await client.request(
        "DELETE",
        "/api/v1/users/me",
        json={"password": "CorrectHorse9"},
        headers=bearer,
    )

    assert response.status_code == 204
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": "maya@example.com", "password": "CorrectHorse9"},
    )
    assert login.status_code == 401
