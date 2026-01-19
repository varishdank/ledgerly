from __future__ import annotations

from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from httpx import AsyncClient

TODAY = datetime.now(ZoneInfo("America/New_York")).date().isoformat()


async def create_account(
    client: AsyncClient, bearer: dict[str, str], **overrides: Any
) -> dict[str, Any]:
    payload: dict[str, Any] = {"name": "Everyday Checking", "type": "checking"}
    payload.update(overrides)
    response = await client.post("/api/v1/accounts", json=payload, headers=bearer)
    assert response.status_code == 201, response.text
    return response.json()


async def category_by_name(
    client: AsyncClient, bearer: dict[str, str], name: str
) -> dict[str, Any]:
    response = await client.get(
        "/api/v1/categories", params={"include_archived": "true"}, headers=bearer
    )
    assert response.status_code == 200, response.text
    for category in response.json():
        if category["name"] == name:
            return category
    raise AssertionError(f"Category {name!r} not found")


async def create_transaction(
    client: AsyncClient,
    bearer: dict[str, str],
    account_id: str,
    category_id: str,
    **overrides: Any,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "account_id": account_id,
        "category_id": category_id,
        "amount_minor": 1500,
        "transaction_date": TODAY,
        "description": "Coffee",
    }
    payload.update(overrides)
    response = await client.post("/api/v1/transactions", json=payload, headers=bearer)
    assert response.status_code == 201, response.text
    return response.json()
