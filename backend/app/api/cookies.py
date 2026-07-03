from __future__ import annotations

from fastapi import Response

from app.core.config import Settings


def set_refresh_cookie(response: Response, raw_token: str, settings: Settings) -> None:
    response.set_cookie(
        key=settings.effective_cookie_name,
        value=raw_token,
        max_age=settings.refresh_token_ttl_seconds,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path=settings.cookie_path,
    )
    # JS-readable companion so the SPA can tell "no session cookie at all"
    # apart from "session expired" without firing a doomed refresh request
    # (which logs a 401 to the console on every fresh visit).
    response.set_cookie(
        key=settings.session_hint_cookie_name,
        value="1",
        max_age=settings.refresh_token_ttl_seconds,
        httponly=False,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )


def clear_refresh_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=settings.effective_cookie_name,
        path=settings.cookie_path,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
    )
    response.delete_cookie(
        key=settings.session_hint_cookie_name,
        path="/",
        httponly=False,
        secure=settings.cookie_secure,
        samesite="lax",
    )
