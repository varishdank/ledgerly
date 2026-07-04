from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import BadRequest, Conflict, Unauthorized
from app.core.security import (
    DUMMY_HASH,
    create_access_token,
    generate_refresh_token,
    hash_ip,
    hash_password,
    hash_refresh_token,
    password_needs_rehash,
    verify_password,
)
from app.models.user import RefreshToken, User
from app.repositories.categories import CategoryRepository
from app.repositories.presets import SavedViewRepository
from app.repositories.refresh_tokens import RefreshTokenRepository
from app.repositories.users import UserRepository
from app.schemas.auth import LoginRequest, RegisterRequest


@dataclass(slots=True)
class AuthResult:
    access_token: str
    expires_in: int
    refresh_token: str | None
    user: User | None


class AuthService:
    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.session = session
        self.settings = settings
        self.users = UserRepository(session)
        self.refresh_tokens = RefreshTokenRepository(session)
        self.categories = CategoryRepository(session)
        self.saved_views = SavedViewRepository(session)

    async def register(
        self,
        payload: RegisterRequest,
        *,
        user_agent: str | None,
        ip: str,
    ) -> AuthResult:
        email = str(payload.email).lower()
        if await self.users.get_by_email(email) is not None:
            raise Conflict(
                "An account with this email already exists.",
                code="email_taken",
            )

        user = await self.users.create(
            email=email,
            password_hash=hash_password(payload.password),
            display_name=payload.display_name,
            base_currency=payload.base_currency,
            timezone=payload.timezone,
        )
        await self.categories.seed_defaults(user.id)
        await self._seed_default_presets(user.id)

        raw_refresh, _ = await self._issue_refresh(
            user.id, family_id=uuid4(), user_agent=user_agent, ip=ip
        )
        await self.session.commit()
        await self.session.refresh(user)

        access_token, expires_in = create_access_token(user.id, self.settings)
        return AuthResult(access_token, expires_in, raw_refresh, user)

    async def _seed_default_presets(self, user_id: UUID) -> None:
        defaults = (
            ("Last 6 months", {"preset": "last-6"}),
            ("Recent expenses", {"preset": "last-3", "kind": "expense"}),
            ("Income this month", {"preset": "this-month", "kind": "income"}),
        )
        for name, params in defaults:
            await self.saved_views.create(user_id=user_id, name=name, params=params)

    async def login(
        self,
        payload: LoginRequest,
        *,
        user_agent: str | None,
        ip: str,
    ) -> AuthResult:
        email = str(payload.email).lower()
        user = await self.users.get_by_email(email)

        if user is None:
            # Equalize timing so unknown emails are not distinguishable.
            verify_password(payload.password, DUMMY_HASH)
            raise self._invalid_credentials()

        if not verify_password(payload.password, user.password_hash):
            raise self._invalid_credentials()

        if not user.is_active:
            raise Unauthorized("This account is not active.", code="session_revoked")

        if password_needs_rehash(user.password_hash):
            user.password_hash = hash_password(payload.password)

        await self.users.touch_login(user, datetime.now(UTC))
        raw_refresh, _ = await self._issue_refresh(
            user.id, family_id=uuid4(), user_agent=user_agent, ip=ip
        )
        await self.session.commit()
        await self.session.refresh(user)

        access_token, expires_in = create_access_token(user.id, self.settings)
        return AuthResult(access_token, expires_in, raw_refresh, user)

    async def refresh(
        self,
        raw_refresh: str | None,
        *,
        user_agent: str | None,
        ip: str,
    ) -> AuthResult:
        if not raw_refresh:
            raise Unauthorized("Refresh token is missing.", code="invalid_token")

        token = await self.refresh_tokens.get_by_hash(hash_refresh_token(raw_refresh))
        if token is None:
            raise Unauthorized("Refresh token is invalid.", code="invalid_token")

        now = datetime.now(UTC)

        if token.revoked_at is not None:
            grace = timedelta(seconds=self.settings.refresh_grace_seconds)
            if token.replaced_by_id is not None and now - token.revoked_at <= grace:
                # Concurrent tab refresh: mint an access token, keep the cookie untouched.
                access_token, expires_in = create_access_token(token.user_id, self.settings)
                return AuthResult(access_token, expires_in, None, None)

            await self.refresh_tokens.revoke_family(token.family_id, at=now)
            await self.session.commit()
            raise Unauthorized(
                "Refresh token reuse detected. Please sign in again.",
                code="token_reuse",
            )

        if token.expires_at <= now:
            raise Unauthorized("Refresh token has expired.", code="token_expired")

        family_started = await self.refresh_tokens.family_started_at(token.family_id)
        if family_started is not None and now - family_started >= timedelta(
            days=self.settings.refresh_family_ttl_days
        ):
            await self.refresh_tokens.revoke_family(token.family_id, at=now)
            await self.session.commit()
            raise Unauthorized(
                "Session has reached its maximum lifetime. Please sign in again.",
                code="session_revoked",
            )

        raw_successor, successor = await self._issue_refresh(
            token.user_id,
            family_id=token.family_id,
            user_agent=user_agent,
            ip=ip,
        )

        await self.refresh_tokens.mark_rotated(token, replaced_by_id=successor.id, at=now)
        await self.session.commit()

        access_token, expires_in = create_access_token(token.user_id, self.settings)
        return AuthResult(access_token, expires_in, raw_successor, None)

    async def logout(self, raw_refresh: str | None) -> None:
        if not raw_refresh:
            return
        token = await self.refresh_tokens.get_by_hash(hash_refresh_token(raw_refresh))
        if token is None:
            return
        await self.refresh_tokens.revoke_family(token.family_id, at=datetime.now(UTC))
        await self.session.commit()

    async def logout_all(self, user_id: UUID) -> None:
        await self.refresh_tokens.revoke_all(user_id, at=datetime.now(UTC))
        await self.session.commit()

    async def change_password(
        self,
        user: User,
        *,
        current_password: str,
        new_password: str,
        raw_refresh: str | None,
    ) -> None:
        if not verify_password(current_password, user.password_hash):
            raise BadRequest(
                "Current password is incorrect.",
                code="invalid_credentials",
                details=[{"field": "current_password", "code": "invalid", "message": "Incorrect"}],
            )

        user.password_hash = hash_password(new_password)
        now = datetime.now(UTC)
        current_family = (
            await self.refresh_tokens.family_of(hash_refresh_token(raw_refresh))
            if raw_refresh
            else None
        )
        if current_family is not None:
            await self.refresh_tokens.revoke_all_except_family(user.id, current_family, at=now)
        else:
            await self.refresh_tokens.revoke_all(user.id, at=now)
        await self.session.commit()

    async def _issue_refresh(
        self,
        user_id: UUID,
        *,
        family_id: UUID,
        user_agent: str | None,
        ip: str,
    ) -> tuple[str, RefreshToken]:
        raw, token_hash = generate_refresh_token()
        expires_at = datetime.now(UTC) + timedelta(days=self.settings.refresh_token_ttl_days)
        token = await self.refresh_tokens.create(
            user_id=user_id,
            family_id=family_id,
            token_hash=token_hash,
            expires_at=expires_at,
            user_agent=user_agent,
            ip_hash=hash_ip(ip),
        )
        return raw, token

    @staticmethod
    def _invalid_credentials() -> Unauthorized:
        return Unauthorized("Email or password is incorrect.", code="invalid_credentials")
