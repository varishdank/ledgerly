from __future__ import annotations

from datetime import date, timedelta

from httpx import AsyncClient

from tests.conftest import registration_payload
from tests.helpers import TODAY

TODAY_DATE = date.fromisoformat(TODAY)


async def _create_goal(client: AsyncClient, bearer: dict[str, str], **overrides: object):
    payload: dict[str, object] = {
        "name": "Japan trip",
        "target_minor": 450_000,
        "deadline": (TODAY_DATE + timedelta(days=240)).isoformat(),
        "note": "Flights and ten days",
    }
    payload.update(overrides)
    return await client.post("/api/v1/goals", json=payload, headers=bearer)


async def _contribute(
    client: AsyncClient, bearer: dict[str, str], goal_id: str, **overrides: object
):
    payload: dict[str, object] = {
        "amount_minor": 50_000,
        "contributed_on": TODAY,
        "note": "Monthly transfer",
    }
    payload.update(overrides)
    return await client.post(f"/api/v1/goals/{goal_id}/contributions", json=payload, headers=bearer)


async def test_goal_progress_and_contribution_log(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    created = await _create_goal(client, bearer)
    assert created.status_code == 201, created.text
    goal = created.json()
    assert goal["status"] == "active"
    assert goal["progress"] == 0
    assert goal["pace"] == "on_track"
    assert goal["contributions"] == []

    contribution = await _contribute(client, bearer, goal["id"])
    assert contribution.status_code == 201, contribution.text

    detail = await client.get(f"/api/v1/goals/{goal['id']}", headers=bearer)
    body = detail.json()
    assert body["contributed_minor"] == 50_000
    assert body["remaining_minor"] == 400_000
    assert body["progress"] == 0.1111
    assert body["contribution_count"] == 1
    assert body["contributions"][0]["note"] == "Monthly transfer"


async def test_goal_without_deadline_has_no_deadline_pace(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    goal = (await _create_goal(client, bearer, deadline=None)).json()

    assert goal["pace"] == "no_deadline"


async def test_past_deadline_is_behind(client: AsyncClient, bearer: dict[str, str]) -> None:
    goal = (
        await _create_goal(client, bearer, deadline=(TODAY_DATE - timedelta(days=1)).isoformat())
    ).json()

    assert goal["pace"] == "behind"


async def test_reaching_target_derives_achieved_status(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    goal = (await _create_goal(client, bearer, target_minor=10_000)).json()
    await _contribute(client, bearer, goal["id"], amount_minor=12_000)

    detail = await client.get(f"/api/v1/goals/{goal['id']}", headers=bearer)

    body = detail.json()
    assert body["status"] == "achieved"
    assert body["pace"] == "achieved"
    assert body["progress"] == 1.0
    assert body["remaining_minor"] == 0
    assert body["contributed_minor"] == 12_000


async def test_contribution_delete_recomputes_progress(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    goal = (await _create_goal(client, bearer)).json()
    contribution = (await _contribute(client, bearer, goal["id"])).json()

    deleted = await client.delete(
        f"/api/v1/goals/{goal['id']}/contributions/{contribution['id']}",
        headers=bearer,
    )
    assert deleted.status_code == 200

    detail = await client.get(f"/api/v1/goals/{goal['id']}", headers=bearer)
    assert detail.json()["contributed_minor"] == 0
    assert detail.json()["contribution_count"] == 0
    assert detail.json()["status"] == "active"


async def test_goal_delete_requires_removing_contributions_first(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    goal = (await _create_goal(client, bearer)).json()
    contribution = (await _contribute(client, bearer, goal["id"])).json()

    blocked = await client.delete(f"/api/v1/goals/{goal['id']}", headers=bearer)
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "goal_has_contributions"

    await client.delete(
        f"/api/v1/goals/{goal['id']}/contributions/{contribution['id']}",
        headers=bearer,
    )
    deleted = await client.delete(f"/api/v1/goals/{goal['id']}", headers=bearer)
    assert deleted.status_code == 204


async def test_archive_hides_goal_and_blocks_contributions(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    goal = (await _create_goal(client, bearer)).json()

    archived = await client.post(f"/api/v1/goals/{goal['id']}/archive", headers=bearer)
    assert archived.status_code == 200
    assert archived.json()["status"] == "archived"

    listed = await client.get("/api/v1/goals", headers=bearer)
    assert listed.json() == []

    listed_all = await client.get(
        "/api/v1/goals", params={"include_archived": "true"}, headers=bearer
    )
    assert [item["id"] for item in listed_all.json()] == [goal["id"]]

    rejected = await _contribute(client, bearer, goal["id"])
    assert rejected.status_code == 422
    assert rejected.json()["error"]["details"][0]["field"] == "goal_id"


async def test_update_goal_allows_clearing_optional_fields(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    goal = (await _create_goal(client, bearer)).json()

    updated = await client.patch(
        f"/api/v1/goals/{goal['id']}",
        json={"name": "Kyoto trip", "target_minor": 500_000, "deadline": None, "note": None},
        headers=bearer,
    )

    assert updated.status_code == 200
    body = updated.json()
    assert body["name"] == "Kyoto trip"
    assert body["target_minor"] == 500_000
    assert body["deadline"] is None
    assert body["note"] is None
    assert body["pace"] == "no_deadline"


async def test_goal_update_rejects_null_target(client: AsyncClient, bearer: dict[str, str]) -> None:
    goal = (await _create_goal(client, bearer)).json()

    response = await client.patch(
        f"/api/v1/goals/{goal['id']}", json={"target_minor": None}, headers=bearer
    )

    assert response.status_code == 422


async def test_goals_are_tenant_scoped(client: AsyncClient, bearer: dict[str, str]) -> None:
    goal = (await _create_goal(client, bearer)).json()
    other = await client.post(
        "/api/v1/auth/register",
        json=registration_payload(email="other@example.com"),
    )
    other_bearer = {"Authorization": f"Bearer {other.json()['access_token']}"}

    read = await client.get(f"/api/v1/goals/{goal['id']}", headers=other_bearer)
    contribute = await _contribute(client, other_bearer, goal["id"])

    assert read.status_code == 404
    assert contribute.status_code == 404
