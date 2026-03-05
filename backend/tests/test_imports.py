from __future__ import annotations

from datetime import date, timedelta

from httpx import AsyncClient

from tests.conftest import registration_payload
from tests.helpers import TODAY, create_account

CSV_CONTENT = (
    "Date,Description,Amount,Category\n"
    f"{TODAY},WHOLE FOODS #1023,-84.21,Groceries\n"
    f"{TODAY},PAYMENT THANK YOU,1200.00,Salary\n"
    f"{TODAY},UNKNOWN SHOP,-12.50,Fun Stuff\n"
)


async def _upload(
    client: AsyncClient,
    bearer: dict[str, str],
    account_id: str,
    *,
    content: str | bytes = CSV_CONTENT,
    filename: str = "sample.csv",
) -> object:
    payload = content.encode("utf-8") if isinstance(content, str) else content
    return await client.post(
        "/api/v1/imports",
        files={"file": (filename, payload, "text/csv")},
        data={"account_id": account_id},
        headers=bearer,
    )


async def _mapping(
    client: AsyncClient,
    bearer: dict[str, str],
    batch_id: str,
    **overrides: object,
):
    payload: dict[str, object] = {
        "date": "Date",
        "description": "Description",
        "amount": "Amount",
        "date_format": "YYYY-MM-DD",
        "decimal_separator": ".",
        "sign_convention": "signed",
    }
    payload.update(overrides)
    return await client.put(f"/api/v1/imports/{batch_id}/mapping", json=payload, headers=bearer)


async def _prepare(
    client: AsyncClient,
    bearer: dict[str, str],
    account_id: str,
    *,
    content: str | bytes = CSV_CONTENT,
) -> dict:
    upload = await _upload(client, bearer, account_id, content=content)
    assert upload.status_code == 201, upload.text
    batch = upload.json()
    mapped = await _mapping(client, bearer, batch["id"])
    assert mapped.status_code == 200, mapped.text
    return mapped.json()


async def test_upload_detects_file_and_suggests_mapping(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    account = await create_account(client, bearer)

    response = await _upload(client, bearer, account["id"])

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "analyzed"
    assert body["detected"] == {
        "encoding": "utf-8",
        "delimiter": ",",
        "has_header": True,
        "columns": ["Date", "Description", "Amount", "Category"],
    }
    assert body["suggested_mapping"]["date"] == "Date"
    assert body["suggested_mapping"]["description"] == "Description"
    assert body["suggested_mapping"]["amount"] == "Amount"
    assert body["suggested_mapping"]["date_format"] == "YYYY-MM-DD"
    assert body["row_count"] == 3
    assert body["valid_count"] == 3
    assert body["preview"][0]["description"] == "WHOLE FOODS #1023"
    assert body["preview"][0]["kind"] == "expense"
    assert body["preview"][0]["amount_minor"] == 8421
    assert body["preview"][1]["kind"] == "income"
    assert body["preview"][2]["category_name"] == "Other"


async def test_commit_imports_valid_rows_and_skips_duplicates(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    account = await create_account(client, bearer)
    batch = await _prepare(client, bearer, account["id"])
    assert batch["status"] == "mapped"
    assert batch["valid_count"] == 3
    assert batch["duplicate_count"] == 0

    committed = await client.post(f"/api/v1/imports/{batch['id']}/commit", headers=bearer)
    assert committed.status_code == 200, committed.text
    result = committed.json()
    assert result["status"] == "committed"
    assert result["row_count"] == 3
    assert result["imported_count"] == 3
    assert result["duplicate_count"] == 0
    assert result["error_count"] == 0
    assert result["committed_at"] is not None

    transactions = await client.get(
        "/api/v1/transactions",
        params={
            "date_from": TODAY,
            "date_to": (date.fromisoformat(TODAY) + timedelta(days=1)).isoformat(),
        },
        headers=bearer,
    )
    assert transactions.status_code == 200
    assert transactions.json()["meta"]["total"] == 3

    second = await _prepare(client, bearer, account["id"])
    assert second["valid_count"] == 0
    assert second["duplicate_count"] == 3

    repeated = await client.post(f"/api/v1/imports/{second['id']}/commit", headers=bearer)
    assert repeated.status_code == 200
    assert repeated.json()["imported_count"] == 0
    assert repeated.json()["duplicate_count"] == 3


async def test_commit_requires_mapping(client: AsyncClient, bearer: dict[str, str]) -> None:
    account = await create_account(client, bearer)
    upload = await _upload(client, bearer, account["id"])
    batch = upload.json()

    response = await client.post(f"/api/v1/imports/{batch['id']}/commit", headers=bearer)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "import_not_mapped"


async def test_committed_batch_cannot_be_remapped(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    account = await create_account(client, bearer)
    batch = await _prepare(client, bearer, account["id"])
    await client.post(f"/api/v1/imports/{batch['id']}/commit", headers=bearer)

    response = await _mapping(client, bearer, batch["id"])

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "state_conflict"


async def test_undo_soft_deletes_transactions_and_releases_fingerprints(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    account = await create_account(client, bearer)
    batch = await _prepare(client, bearer, account["id"])
    await client.post(f"/api/v1/imports/{batch['id']}/commit", headers=bearer)

    undo = await client.post(f"/api/v1/imports/{batch['id']}/undo", headers=bearer)

    assert undo.status_code == 200, undo.text
    assert undo.json()["undone_count"] == 3
    assert undo.json()["undone_at"] is not None

    transactions = await client.get(
        "/api/v1/transactions", params={"date_from": TODAY}, headers=bearer
    )
    assert transactions.json()["meta"]["total"] == 0

    again = await _prepare(client, bearer, account["id"])
    assert again["duplicate_count"] == 0
    recommitted = await client.post(f"/api/v1/imports/{again['id']}/commit", headers=bearer)
    assert recommitted.json()["imported_count"] == 3

    repeated_undo = await client.post(f"/api/v1/imports/{batch['id']}/undo", headers=bearer)
    assert repeated_undo.status_code == 409


async def test_debit_credit_mapping_and_decimal_comma(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    account = await create_account(client, bearer)
    content = f"Datum;Beschreibung;Soll;Haben\n{TODAY};Bäckerei;12,50;\n{TODAY};Gehalt;;2.400,00\n"
    upload = await _upload(client, bearer, account["id"], content=content)
    assert upload.status_code == 201, upload.text
    batch = upload.json()
    assert batch["detected"]["delimiter"] == ";"

    mapped = await _mapping(
        client,
        bearer,
        batch["id"],
        date="Datum",
        description="Beschreibung",
        amount=None,
        debit="Soll",
        credit="Haben",
        date_format="YYYY-MM-DD",
        decimal_separator=",",
        sign_convention="debit_credit",
    )
    assert mapped.status_code == 200, mapped.text
    body = mapped.json()
    assert body["preview"][0]["amount_minor"] == 1250
    assert body["preview"][0]["kind"] == "expense"
    assert body["preview"][1]["amount_minor"] == 240000
    assert body["preview"][1]["kind"] == "income"

    committed = await client.post(f"/api/v1/imports/{batch['id']}/commit", headers=bearer)
    assert committed.json()["imported_count"] == 2


async def test_invalid_rows_are_reported_and_skipped(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    account = await create_account(client, bearer)
    tomorrow = (date.fromisoformat(TODAY) + timedelta(days=1)).isoformat()
    content = (
        "Date,Description,Amount\n"
        f"{TODAY},Good row,-10.00\n"
        f"nonsense,Bad date,-5.00\n"
        f"{tomorrow},Future,-1.00\n"
        f"{TODAY},,-113.00\n"
    )
    upload = await _upload(client, bearer, account["id"], content=content)
    batch = upload.json()

    mapped = await _mapping(client, bearer, batch["id"])
    assert mapped.status_code == 200, mapped.text
    body = mapped.json()
    assert body["valid_count"] == 1
    assert body["invalid_count"] == 3
    assert body["preview"][1]["status"] == "invalid"
    assert body["preview"][1]["errors"][0]["code"] == "invalid_date"
    assert body["preview"][2]["errors"][0]["code"] == "future_date"
    assert body["preview"][3]["errors"][0]["code"] == "required"

    committed = await client.post(f"/api/v1/imports/{batch['id']}/commit", headers=bearer)
    result = committed.json()
    assert result["imported_count"] == 1
    assert result["error_count"] == 3


async def test_encoding_detection_and_unsupported_upload(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    account = await create_account(client, bearer)
    content = (f"Date,Description,Amount\n{TODAY},Café,-10.00\n").encode("cp1252")
    upload = await _upload(client, bearer, account["id"], content=content)
    assert upload.status_code == 201, upload.text
    batch = upload.json()
    assert batch["detected"]["encoding"] == "windows-1252"
    assert batch["preview"][0]["description"] == "Café"

    wrong_type = await client.post(
        "/api/v1/imports",
        files={"file": ("sample.pdf", b"%PDF", "application/pdf")},
        data={"account_id": account["id"]},
        headers=bearer,
    )
    assert wrong_type.status_code == 415


async def test_imports_are_isolated_per_user(client: AsyncClient, bearer: dict[str, str]) -> None:
    account = await create_account(client, bearer)
    upload = await _upload(client, bearer, account["id"])
    batch = upload.json()

    other = await client.post(
        "/api/v1/auth/register",
        json=registration_payload(email="other@example.com"),
    )
    other_bearer = {"Authorization": f"Bearer {other.json()['access_token']}"}

    response = await client.get(f"/api/v1/imports/{batch['id']}", headers=other_bearer)

    assert response.status_code == 404


async def test_import_history_lists_batches(client: AsyncClient, bearer: dict[str, str]) -> None:
    account = await create_account(client, bearer)
    await _prepare(client, bearer, account["id"])

    history = await client.get("/api/v1/imports", headers=bearer)

    assert history.status_code == 200
    [batch] = history.json()
    assert batch["filename"] == "sample.csv"
    assert batch["account"]["name"] == "Everyday Checking"
    assert batch["status"] == "mapped"


async def test_slash_date_format_disambiguated_by_day_components(
    client: AsyncClient, bearer: dict[str, str]
) -> None:
    account = await create_account(client, bearer)
    uk_content = "Date,Description,Amount\n05/11/2026,Small day,-10.00\n30/11/2026,Big day,-20.00\n"
    uk = await _upload(client, bearer, account["id"], content=uk_content)
    assert uk.json()["suggested_mapping"]["date_format"] == "DD/MM/YYYY"

    us_content = "Date,Description,Amount\n11/05/2026,Small day,-10.00\n11/30/2026,Big day,-20.00\n"
    us = await _upload(client, bearer, account["id"], content=us_content)
    assert us.json()["suggested_mapping"]["date_format"] == "MM/DD/YYYY"
