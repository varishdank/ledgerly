from __future__ import annotations

from datetime import date, timedelta

from httpx import AsyncClient

from tests.helpers import TODAY, category_by_name, create_account, create_transaction


async def test_export_streams_filtered_rows_as_excel_friendly_csv(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    account = await create_account(client, bearer)
    groceries = await category_by_name(client, bearer, "Groceries")
    salary = await category_by_name(client, bearer, "Salary")
    await create_transaction(
        client,
        bearer,
        account["id"],
        groceries["id"],
        amount_minor=8421,
        description='Whole Foods, "organic"',
        notes="=SUM(A1:A2)",
    )
    await create_transaction(
        client,
        bearer,
        account["id"],
        salary["id"],
        amount_minor=250_000,
        description="October salary",
    )
    tomorrow = (date.fromisoformat(TODAY) + timedelta(days=1)).isoformat()

    response = await client.get(
        "/api/v1/exports/transactions.csv",
        params={"date_from": TODAY, "date_to": tomorrow, "kind": "expense"},
        headers=bearer,
    )

    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/csv")
    assert response.content.startswith(b"\xef\xbb\xbf")
    assert "ledgerly-transactions-" in response.headers["content-disposition"]
    text = response.content.decode("utf-8-sig")
    lines = text.split("\r\n")
    assert lines[0] == (
        "transaction_id,date,account,category,kind,amount,currency,description,notes,tags"
    )
    assert len([line for line in lines if line]) == 2
    assert '"Whole Foods, ""organic"""' in lines[1]
    assert "'=SUM(A1:A2)" in lines[1]
    assert ",84.21," in lines[1]
    assert "October salary" not in text


async def test_export_excludes_soft_deleted_transactions(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    account = await create_account(client, bearer)
    groceries = await category_by_name(client, bearer, "Groceries")
    transaction = await create_transaction(
        client,
        bearer,
        account["id"],
        groceries["id"],
        description="Delete me",
    )
    await client.delete(f"/api/v1/transactions/{transaction['id']}", headers=bearer)

    response = await client.get(
        "/api/v1/exports/transactions.csv",
        params={"date_from": TODAY},
        headers=bearer,
    )

    assert response.status_code == 200
    assert "Delete me" not in response.content.decode("utf-8-sig")


async def test_export_rejects_inverted_ranges(client: AsyncClient, bearer: dict[str, str]) -> None:
    tomorrow = (date.fromisoformat(TODAY) + timedelta(days=1)).isoformat()

    response = await client.get(
        "/api/v1/exports/transactions.csv",
        params={"date_from": tomorrow, "date_to": TODAY},
        headers=bearer,
    )

    assert response.status_code == 422
