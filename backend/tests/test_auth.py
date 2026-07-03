from __future__ import annotations

from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.finance import Category
from tests.conftest import registration_payload


async def test_register_returns_session_and_seeds_categories(
    client: AsyncClient, session: AsyncSession
) -> None:
    response = await client.post("/api/v1/auth/register", json=registration_payload())

    assert response.status_code == 201
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 900
    assert body["user"]["email"] == "maya@example.com"
    assert body["user"]["has_financial_data"] is False
    assert "refresh_token" in response.cookies

    me = await client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {body['access_token']}"},
    )
    assert me.status_code == 200
    assert me.json()["display_name"] == "Maya Chen"

    category_count = await session.scalar(select(func.count()).select_from(Category))
    assert category_count == 16


async def test_register_rejects_duplicate_email(client: AsyncClient) -> None:
    await client.post("/api/v1/auth/register", json=registration_payload())

    response = await client.post(
        "/api/v1/auth/register",
        json=registration_payload(display_name="Someone Else"),
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "email_taken"
    assert response.headers["X-Request-ID"]


@pytest.mark.parametrize(
    "password",
    ["short", "1234567890123", "password123"],
)
async def test_register_enforces_password_policy(client: AsyncClient, password: str) -> None:
    response = await client.post(
        "/api/v1/auth/register", json=registration_payload(password=password)
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


async def test_login_rejects_unknown_email_and_wrong_password(
    client: AsyncClient, registered: dict[str, Any]
) -> None:
    unknown = await client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@example.com", "password": "CorrectHorse9"},
    )
    wrong = await client.post(
        "/api/v1/auth/login",
        json={"email": "maya@example.com", "password": "WrongPassword9"},
    )

    assert unknown.status_code == 401
    assert wrong.status_code == 401
    assert unknown.json()["error"]["code"] == "invalid_credentials"
    assert wrong.json()["error"]["code"] == "invalid_credentials"
    assert unknown.json()["error"]["message"] == wrong.json()["error"]["message"]


async def test_login_rotates_in_a_new_session_family(
    client: AsyncClient, registered: dict[str, Any]
) -> None:
    first_cookie = client.cookies.get("refresh_token")

    response = await client.post(
        "/api/v1/auth/login",
        json={"email": "maya@example.com", "password": "CorrectHorse9"},
    )

    assert response.status_code == 200
    assert client.cookies.get("refresh_token") != first_cookie


async def test_refresh_rotates_the_cookie(client: AsyncClient) -> None:
    await client.post("/api/v1/auth/register", json=registration_payload())
    original = client.cookies.get("refresh_token")

    response = await client.post("/api/v1/auth/refresh")

    assert response.status_code == 200
    assert response.json()["access_token"]
    assert client.cookies.get("refresh_token") not in {None, original}


async def test_refresh_within_grace_returns_access_token(
    client: AsyncClient, session: AsyncSession
) -> None:
    from datetime import UTC, datetime, timedelta

    from sqlalchemy import update

    from app.models.user import RefreshToken

    await client.post("/api/v1/auth/register", json=registration_payload())
    original = client.cookies.get("refresh_token")
    await client.post("/api/v1/auth/refresh")

    # Mark the rotated token as revoked a moment ago, simulating a concurrent tab.
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.replaced_by_id.is_not(None))
        .values(revoked_at=datetime.now(UTC) - timedelta(seconds=2))
    )
    await session.commit()

    client.cookies.clear()
    client.cookies.set("refresh_token", original)
    response = await client.post("/api/v1/auth/refresh")

    assert response.status_code == 200
    assert response.json()["access_token"]


async def test_refresh_reuse_after_grace_revokes_the_family(
    client: AsyncClient, session: AsyncSession
) -> None:
    from datetime import UTC, datetime, timedelta

    from sqlalchemy import update

    from app.models.user import RefreshToken

    await client.post("/api/v1/auth/register", json=registration_payload())
    original = client.cookies.get("refresh_token")
    await client.post("/api/v1/auth/refresh")
    rotated = client.cookies.get("refresh_token")

    await session.execute(
        update(RefreshToken).values(revoked_at=datetime.now(UTC) - timedelta(minutes=5))
    )
    await session.commit()

    client.cookies.clear()
    client.cookies.set("refresh_token", original)
    replay = await client.post("/api/v1/auth/refresh")

    client.cookies.clear()
    client.cookies.set("refresh_token", rotated)
    after_replay = await client.post("/api/v1/auth/refresh")

    assert replay.status_code == 401
    assert replay.json()["error"]["code"] == "token_reuse"
    assert after_replay.status_code == 401


async def test_logout_revokes_the_session(client: AsyncClient) -> None:
    await client.post("/api/v1/auth/register", json=registration_payload())
    cookie = client.cookies.get("refresh_token")

    logout = await client.post("/api/v1/auth/logout")
    refresh = await client.post(
        "/api/v1/auth/refresh", headers={"Cookie": f"refresh_token={cookie}"}
    )

    assert logout.status_code == 204
    assert refresh.status_code == 401


async def test_me_requires_a_bearer_token(client: AsyncClient) -> None:
    response = await client.get("/api/v1/users/me")

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert response.json()["error"]["code"] == "invalid_token"


async def test_me_rejects_a_tampered_token(client: AsyncClient, registered: dict[str, Any]) -> None:
    token = registered["access_token"]
    tampered = token[:-2] + ("aa" if not token.endswith("aa") else "bb")

    response = await client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {tampered}"})

    assert response.status_code == 401


async def test_session_hint_cookie_set_on_register_and_cleared_on_logout_all(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    registered = await client.post(
        "/api/v1/auth/register", json=registration_payload(email="hint@example.com")
    )
    assert "ledgerly_session_hint=1" in registered.headers.get("set-cookie", "")
    assert client.cookies.get("ledgerly_session_hint") == "1"

    logout_all = await client.post("/api/v1/auth/logout-all", headers=bearer)
    assert logout_all.status_code == 204
    assert client.cookies.get("ledgerly_session_hint") is None

    refresh = await client.post("/api/v1/auth/refresh")
    assert refresh.status_code == 401


async def test_logout_all_requires_a_bearer_token(client: AsyncClient) -> None:
    response = await client.post("/api/v1/auth/logout-all")

    assert response.status_code == 401
