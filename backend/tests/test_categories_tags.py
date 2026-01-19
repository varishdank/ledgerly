from __future__ import annotations

from httpx import AsyncClient

from tests.helpers import category_by_name, create_account, create_transaction


async def test_registration_seeds_sixteen_categories(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    response = await client.get("/api/v1/categories", headers=bearer)

    assert response.status_code == 200
    categories = response.json()
    assert len(categories) == 16
    assert {category["kind"] for category in categories} == {"income", "expense"}
    assert all(category["is_system"] for category in categories)


async def test_create_and_filter_categories(client: AsyncClient, bearer: dict[str, str]) -> None:
    created = await client.post(
        "/api/v1/categories",
        json={"name": "Pets", "kind": "expense", "color": "#123ABC", "icon": "paw"},
        headers=bearer,
    )

    assert created.status_code == 201
    assert created.json()["name"] == "Pets"

    filtered = await client.get("/api/v1/categories", params={"kind": "income"}, headers=bearer)
    assert {category["kind"] for category in filtered.json()} == {"income"}


async def test_duplicate_category_name_within_kind_is_rejected(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    response = await client.post(
        "/api/v1/categories",
        json={"name": "groceries", "kind": "expense"},
        headers=bearer,
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "duplicate_category"


async def test_same_category_name_is_allowed_across_kinds(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    response = await client.post(
        "/api/v1/categories",
        json={"name": "Groceries", "kind": "income"},
        headers=bearer,
    )

    assert response.status_code == 201


async def test_category_kind_is_immutable(client: AsyncClient, bearer: dict[str, str]) -> None:
    groceries = await category_by_name(client, bearer, "Groceries")

    response = await client.patch(
        f"/api/v1/categories/{groceries['id']}",
        json={"kind": "income"},
        headers=bearer,
    )

    assert response.status_code == 422


async def test_archive_and_unarchive_category(client: AsyncClient, bearer: dict[str, str]) -> None:
    groceries = await category_by_name(client, bearer, "Groceries")

    archived = await client.post(f"/api/v1/categories/{groceries['id']}/archive", headers=bearer)
    assert archived.status_code == 200
    assert archived.json()["is_archived"] is True

    replacement = await client.post(
        "/api/v1/categories",
        json={"name": "Groceries", "kind": "expense"},
        headers=bearer,
    )
    assert replacement.status_code == 201

    conflict = await client.post(f"/api/v1/categories/{groceries['id']}/unarchive", headers=bearer)
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "duplicate_category"


async def test_categories_are_scoped_to_the_owner(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    groceries = await category_by_name(client, bearer, "Groceries")
    other = await client.post(
        "/api/v1/auth/register",
        json={
            "display_name": "Other User",
            "email": "other@example.com",
            "password": "AnotherPass9",
        },
    )
    other_bearer = {"Authorization": f"Bearer {other.json()['access_token']}"}

    response = await client.patch(
        f"/api/v1/categories/{groceries['id']}",
        json={"name": "Stolen"},
        headers=other_bearer,
    )

    assert response.status_code == 404


async def test_tags_are_unique_and_detach_on_delete(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    created = await client.post(
        "/api/v1/tags", json={"name": "vacation", "color": "#D97706"}, headers=bearer
    )
    assert created.status_code == 201
    tag = created.json()

    duplicate = await client.post("/api/v1/tags", json={"name": "Vacation"}, headers=bearer)
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "duplicate_tag"

    account = await create_account(client, bearer)
    groceries = await category_by_name(client, bearer, "Groceries")
    transaction = await create_transaction(
        client, bearer, account["id"], groceries["id"], tag_ids=[tag["id"]]
    )
    assert transaction["tags"] == [{"id": tag["id"], "name": "vacation", "color": "#D97706"}]

    deleted = await client.delete(f"/api/v1/tags/{tag['id']}", headers=bearer)
    assert deleted.status_code == 204

    detail = await client.get(f"/api/v1/transactions/{transaction['id']}", headers=bearer)
    assert detail.json()["tags"] == []
