from __future__ import annotations

import math
from datetime import date, timedelta

from httpx import AsyncClient

from app.core.time import add_months
from tests.helpers import TODAY

TODAY_DATE = date.fromisoformat(TODAY)
MONTH_START = TODAY_DATE.replace(day=1)


async def _create_goal(client: AsyncClient, bearer: dict[str, str], **overrides: object):
    payload: dict[str, object] = {
        "name": "Japan trip",
        "target_minor": 450_000,
        "deadline": add_months(MONTH_START, 9).isoformat(),
        "cadence": "monthly",
    }
    payload.update(overrides)
    response = await client.post("/api/v1/goals", json=payload, headers=bearer)
    assert response.status_code == 201, response.text
    return response.json()


async def _contribute(
    client: AsyncClient,
    bearer: dict[str, str],
    goal_id: str,
    contributed_on: date,
    amount_minor: int = 10_000,
):
    response = await client.post(
        f"/api/v1/goals/{goal_id}/contributions",
        json={"amount_minor": amount_minor, "contributed_on": contributed_on.isoformat()},
        headers=bearer,
    )
    assert response.status_code == 201, response.text
    return response.json()


async def test_monthly_suggestion_splits_remaining_over_months_to_deadline(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    goal = await _create_goal(client, bearer)

    assert goal["cadence"] == "monthly"
    assert goal["suggested_contribution_minor"] == math.ceil(450_000 / 9)
    assert goal["reminder_due"] is False
    assert goal["last_contribution_on"] is None


async def test_weekly_suggestion_uses_weeks_to_deadline(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    deadline = TODAY_DATE + timedelta(days=14)
    goal = await _create_goal(
        client, bearer, cadence="weekly", deadline=deadline.isoformat(), target_minor=100_001
    )

    assert goal["suggested_contribution_minor"] == math.ceil(100_001 / 2)


async def test_no_cadence_means_no_suggestion_or_reminder(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    goal = await _create_goal(client, bearer, cadence=None)

    assert goal["cadence"] is None
    assert goal["suggested_contribution_minor"] is None
    assert goal["reminder_due"] is False


async def test_suggestion_without_deadline_uses_default_horizon(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    goal = await _create_goal(client, bearer, deadline=None, target_minor=120_000)

    assert goal["suggested_contribution_minor"] == 10_000


async def test_reminder_due_after_period_without_contribution(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    goal = await _create_goal(client, bearer)
    last_month = add_months(MONTH_START, -1) + timedelta(days=9)
    await _contribute(client, bearer, goal["id"], last_month)

    detail = await client.get(f"/api/v1/goals/{goal['id']}", headers=bearer)
    body = detail.json()
    assert body["reminder_due"] is True
    assert body["last_contribution_on"] == last_month.isoformat()
    assert body["suggested_contribution_minor"] == math.ceil(440_000 / 9)


async def test_reminder_not_due_when_contributed_this_period(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    goal = await _create_goal(client, bearer)
    await _contribute(client, bearer, goal["id"], TODAY_DATE)

    detail = await client.get(f"/api/v1/goals/{goal['id']}", headers=bearer)

    assert detail.json()["reminder_due"] is False


async def test_dismissing_reminder_clears_it_for_the_period(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    goal = await _create_goal(client, bearer)
    await _contribute(client, bearer, goal["id"], add_months(MONTH_START, -1) + timedelta(days=9))

    dismissed = await client.post(f"/api/v1/goals/{goal['id']}/reminder/dismiss", headers=bearer)
    assert dismissed.status_code == 200, dismissed.text
    assert dismissed.json()["reminder_due"] is False
    assert dismissed.json()["suggested_contribution_minor"] is not None

    listed = await client.get("/api/v1/goals", headers=bearer)
    assert listed.json()[0]["reminder_due"] is False


async def test_clearing_cadence_removes_suggestion(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    goal = await _create_goal(client, bearer)

    updated = await client.patch(
        f"/api/v1/goals/{goal['id']}", json={"cadence": None}, headers=bearer
    )

    assert updated.status_code == 200, updated.text
    assert updated.json()["cadence"] is None
    assert updated.json()["suggested_contribution_minor"] is None
    assert updated.json()["reminder_due"] is False


async def test_achieved_goal_has_no_suggestion_or_reminder(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    goal = await _create_goal(client, bearer, target_minor=10_000)
    await _contribute(client, bearer, goal["id"], add_months(MONTH_START, -1) + timedelta(days=9))

    detail = await client.get(f"/api/v1/goals/{goal['id']}", headers=bearer)
    body = detail.json()
    assert body["status"] == "achieved"
    assert body["suggested_contribution_minor"] is None
    assert body["reminder_due"] is False


async def test_dismiss_is_scoped_to_the_owner(client: AsyncClient, bearer: dict[str, str]) -> None:
    goal = await _create_goal(client, bearer)
    other = await client.post(
        "/api/v1/auth/register",
        json={
            "display_name": "Other",
            "email": "other-reminder@example.com",
            "password": "CorrectHorse9",
            "base_currency": "USD",
            "timezone": "America/New_York",
        },
    )
    other_bearer = {"Authorization": f"Bearer {other.json()['access_token']}"}

    response = await client.post(
        f"/api/v1/goals/{goal['id']}/reminder/dismiss", headers=other_bearer
    )

    assert response.status_code == 404
