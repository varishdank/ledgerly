from __future__ import annotations

import asyncio
import os
import subprocess
import sys
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from typing import Any

import asyncpg
import pytest
import pytest_asyncio

BACKEND_DIR = Path(__file__).resolve().parents[1]

TEST_DB_NAME = os.environ.get("TEST_DB_NAME", "ledgerly_test")
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    f"postgresql+asyncpg://ledgerly:ledgerly@localhost:5432/{TEST_DB_NAME}",
)

# Environment must be configured before the application modules are imported,
# because the engine and settings are created at import time.
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["ENVIRONMENT"] = "test"
os.environ["DEMO_SEED"] = "false"
os.environ["RATE_LIMIT_ENABLED"] = "false"
os.environ["COOKIE_SECURE"] = "false"
os.environ["LOG_LEVEL"] = "warning"

from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.db.session import SessionFactory, engine  # noqa: E402
from app.main import create_app  # noqa: E402

get_settings.cache_clear()

_CREDS = {
    "host": os.environ.get("POSTGRES_HOST", "localhost"),
    "port": int(os.environ.get("POSTGRES_PORT", "5432")),
    "user": os.environ.get("POSTGRES_USER", "ledgerly"),
    "password": os.environ.get("POSTGRES_PASSWORD", "ledgerly"),
}


async def _ensure_database() -> None:
    connection = await asyncpg.connect(database="postgres", **_CREDS)
    try:
        exists = await connection.fetchval(
            "SELECT 1 FROM pg_database WHERE datname = $1", TEST_DB_NAME
        )
        if not exists:
            await connection.execute(f'CREATE DATABASE "{TEST_DB_NAME}"')
    finally:
        await connection.close()


@pytest.fixture(scope="session", autouse=True)
def migrated_database() -> Iterator[None]:
    asyncio.run(_ensure_database())
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND_DIR,
        check=True,
        env={**os.environ, "DATABASE_URL": TEST_DATABASE_URL},
        capture_output=True,
    )
    yield


@pytest_asyncio.fixture(autouse=True)
async def clean_database(migrated_database: None) -> AsyncIterator[None]:
    async with engine.begin() as connection:
        await connection.execute(text("TRUNCATE users, refresh_tokens CASCADE"))
    yield


@pytest_asyncio.fixture
async def app() -> AsyncIterator[Any]:
    application = create_app(get_settings())
    async with application.router.lifespan_context(application):
        yield application


@pytest_asyncio.fixture
async def client(app: Any) -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as http:
        yield http


@pytest_asyncio.fixture
async def session() -> AsyncIterator[Any]:
    async with SessionFactory() as db_session:
        yield db_session


def registration_payload(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "display_name": "Maya Chen",
        "email": "maya@example.com",
        "password": "CorrectHorse9",
        "base_currency": "USD",
        "timezone": "America/New_York",
    }
    payload.update(overrides)
    return payload


@pytest_asyncio.fixture
async def registered(client: AsyncClient) -> dict[str, Any]:
    response = await client.post("/api/v1/auth/register", json=registration_payload())
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture
def bearer(registered: dict[str, Any]) -> dict[str, str]:
    return {"Authorization": f"Bearer {registered['access_token']}"}
