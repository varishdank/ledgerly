from __future__ import annotations

from httpx import AsyncClient

from tests.conftest import registration_payload


async def test_create_list_and_delete_preset(client: AsyncClient, bearer: dict[str, str]) -> None:
    created = await client.post(
        "/api/v1/analytics/presets",
        json={
            "name": "Half year",
            "params": {"preset": "last-6", "kind": "expense", "q": "coffee"},
        },
        headers=bearer,
    )
    assert created.status_code == 201, created.text
    preset = created.json()
    assert preset["name"] == "Half year"
    assert preset["params"]["preset"] == "last-6"
    assert preset["params"]["kind"] == "expense"
    assert preset["params"]["q"] == "coffee"

    listed = await client.get("/api/v1/analytics/presets", headers=bearer)
    assert listed.status_code == 200
    assert preset["id"] in [p["id"] for p in listed.json()]

    deleted = await client.delete(f"/api/v1/analytics/presets/{preset['id']}", headers=bearer)
    assert deleted.status_code == 204

    after = await client.get("/api/v1/analytics/presets", headers=bearer)
    assert preset["id"] not in [p["id"] for p in after.json()]


async def test_duplicate_preset_name_is_rejected(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    payload = {"name": "Half year", "params": {"preset": "last-3"}}
    first = await client.post("/api/v1/analytics/presets", json=payload, headers=bearer)
    assert first.status_code == 201, first.text

    second = await client.post(
        "/api/v1/analytics/presets",
        json={"name": "half year", "params": {"preset": "last-6"}},
        headers=bearer,
    )
    assert second.status_code == 409


async def test_preset_params_are_validated(client: AsyncClient, bearer: dict[str, str]) -> None:
    unknown_preset = await client.post(
        "/api/v1/analytics/presets",
        json={"name": "Bad", "params": {"preset": "last-decade"}},
        headers=bearer,
    )
    assert unknown_preset.status_code == 422

    unknown_key = await client.post(
        "/api/v1/analytics/presets",
        json={"name": "Bad", "params": {"bogus": "x"}},
        headers=bearer,
    )
    assert unknown_key.status_code == 422


async def test_default_presets_are_seeded_on_register(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    listed = await client.get("/api/v1/analytics/presets", headers=bearer)

    assert listed.status_code == 200
    names = {preset["name"] for preset in listed.json()}
    assert names == {"Last 6 months", "Recent expenses", "Income this month"}
    by_name = {preset["name"]: preset["params"] for preset in listed.json()}
    assert by_name["Recent expenses"]["preset"] == "last-3"
    assert by_name["Recent expenses"]["kind"] == "expense"


async def test_presets_are_scoped_to_the_owner(client: AsyncClient, bearer: dict[str, str]) -> None:
    created = await client.post(
        "/api/v1/analytics/presets",
        json={"name": "Mine", "params": {"preset": "ytd"}},
        headers=bearer,
    )
    preset_id = created.json()["id"]

    other = await client.post(
        "/api/v1/auth/register",
        json=registration_payload(email="preset-other@example.com"),
    )
    other_bearer = {"Authorization": f"Bearer {other.json()['access_token']}"}

    listed = await client.get("/api/v1/analytics/presets", headers=other_bearer)
    assert preset_id not in [p["id"] for p in listed.json()]

    deleted = await client.delete(f"/api/v1/analytics/presets/{preset_id}", headers=other_bearer)
    assert deleted.status_code == 404
