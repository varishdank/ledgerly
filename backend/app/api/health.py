from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.db.session import engine

router = APIRouter(tags=["Health"])

VERSION = "0.1.0"


@router.get("/health/live")
async def live() -> dict[str, str]:
    return {"status": "ok", "version": VERSION}


@router.get("/health/ready")
async def ready() -> JSONResponse:
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
    except Exception:
        return JSONResponse(
            status_code=503,
            content={"status": "degraded", "checks": {"database": "down"}},
        )
    return JSONResponse(
        status_code=200,
        content={"status": "ok", "checks": {"database": "up"}},
    )
