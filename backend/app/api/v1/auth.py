from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.cookies import clear_refresh_cookie, set_refresh_cookie
from app.api.deps import (
    enforce_rate_limit,
    get_client_ip,
    get_current_user,
    validate_origin,
)
from app.core.config import Settings, get_settings
from app.db.session import get_session
from app.models.user import User
from app.schemas.auth import (
    AccessTokenResponse,
    AuthResponse,
    LoginRequest,
    RegisterRequest,
)
from app.services.auth import AuthService
from app.services.users import UserService

router = APIRouter(prefix="/auth", tags=["Authentication"])


def get_auth_service(
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> AuthService:
    return AuthService(session, settings)


def get_user_service(session: AsyncSession = Depends(get_session)) -> UserService:
    return UserService(session)


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    settings: Settings = Depends(get_settings),
    auth: AuthService = Depends(get_auth_service),
    users: UserService = Depends(get_user_service),
) -> AuthResponse:
    ip = get_client_ip(request)
    await enforce_rate_limit(
        request,
        key=f"register:{ip}",
        limit=3,
        window_seconds=3600,
        settings=settings,
    )

    result = await auth.register(
        payload,
        user_agent=request.headers.get("user-agent"),
        ip=ip,
    )
    if result.user is None or result.refresh_token is None:
        raise RuntimeError("Registration did not produce a complete session")

    set_refresh_cookie(response, result.refresh_token, settings)
    return AuthResponse(
        user=await users.read(result.user),
        access_token=result.access_token,
        expires_in=result.expires_in,
    )


@router.post("/login", response_model=AuthResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    settings: Settings = Depends(get_settings),
    auth: AuthService = Depends(get_auth_service),
    users: UserService = Depends(get_user_service),
) -> AuthResponse:
    ip = get_client_ip(request)
    await enforce_rate_limit(
        request,
        key=f"login:{payload.email}:{ip}",
        limit=5,
        window_seconds=60,
        settings=settings,
    )

    result = await auth.login(
        payload,
        user_agent=request.headers.get("user-agent"),
        ip=ip,
    )
    if result.user is None or result.refresh_token is None:
        raise RuntimeError("Login did not produce a complete session")

    set_refresh_cookie(response, result.refresh_token, settings)
    return AuthResponse(
        user=await users.read(result.user),
        access_token=result.access_token,
        expires_in=result.expires_in,
    )


@router.post("/refresh", response_model=AccessTokenResponse)
async def refresh(
    request: Request,
    response: Response,
    settings: Settings = Depends(get_settings),
    auth: AuthService = Depends(get_auth_service),
) -> AccessTokenResponse:
    await validate_origin(request, settings)
    raw_refresh = request.cookies.get(settings.effective_cookie_name)

    result = await auth.refresh(
        raw_refresh,
        user_agent=request.headers.get("user-agent"),
        ip=get_client_ip(request),
    )
    if result.refresh_token is not None:
        set_refresh_cookie(response, result.refresh_token, settings)

    return AccessTokenResponse(
        access_token=result.access_token,
        expires_in=result.expires_in,
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    request: Request,
    response: Response,
    settings: Settings = Depends(get_settings),
    auth: AuthService = Depends(get_auth_service),
) -> Response:
    await validate_origin(request, settings)
    await auth.logout(request.cookies.get(settings.effective_cookie_name))
    clear_refresh_cookie(response, settings)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.post("/logout-all", status_code=status.HTTP_204_NO_CONTENT)
async def logout_all(
    response: Response,
    user: User = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    auth: AuthService = Depends(get_auth_service),
) -> None:
    await auth.logout_all(user.id)
    clear_refresh_cookie(response, settings)
