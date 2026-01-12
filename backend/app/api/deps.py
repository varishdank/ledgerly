from __future__ import annotations

from uuid import UUID

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.errors import Forbidden, Unauthorized
from app.core.rate_limit import RateLimiter
from app.core.security import decode_access_token
from app.db.session import get_session
from app.models.user import User
from app.repositories.users import UserRepository

bearer_scheme = HTTPBearer(auto_error=False)


def get_limiter(request: Request) -> RateLimiter:
    return request.app.state.rate_limiter


def get_client_ip(request: Request) -> str:
    if request.client is None:
        return "unknown"
    return request.client.host


async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise Unauthorized(
            "Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_id: UUID = decode_access_token(credentials.credentials, settings)
    user = await UserRepository(session).get(user_id)
    if user is None or not user.is_active:
        raise Unauthorized("Session is no longer valid.", code="session_revoked")

    request.state.user_id = str(user.id)
    return user


async def enforce_rate_limit(
    request: Request,
    *,
    key: str,
    limit: int,
    window_seconds: int,
    settings: Settings,
) -> None:
    if not settings.rate_limit_enabled:
        return
    limiter = get_limiter(request)
    await limiter.hit(key, limit=limit, window_seconds=window_seconds)


async def validate_origin(request: Request, settings: Settings) -> None:
    origin = request.headers.get("origin")
    if origin and origin not in settings.allowed_origins:
        raise Forbidden("Request origin is not allowed.", code="origin_not_allowed")
