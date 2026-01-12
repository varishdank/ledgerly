from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import RefreshToken


class RefreshTokenRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(
        self,
        *,
        user_id: UUID,
        family_id: UUID,
        token_hash: str,
        expires_at: datetime,
        user_agent: str | None,
        ip_hash: str | None,
    ) -> RefreshToken:
        token = RefreshToken(
            user_id=user_id,
            family_id=family_id,
            token_hash=token_hash,
            expires_at=expires_at,
            user_agent=(user_agent or "")[:255] or None,
            ip_hash=ip_hash,
        )
        self.session.add(token)
        await self.session.flush()
        return token

    async def get_by_hash(self, token_hash: str) -> RefreshToken | None:
        result = await self.session.execute(
            select(RefreshToken).where(RefreshToken.token_hash == token_hash)
        )
        return result.scalar_one_or_none()

    async def mark_rotated(
        self, token: RefreshToken, *, replaced_by_id: UUID, at: datetime
    ) -> None:
        token.revoked_at = at
        token.replaced_by_id = replaced_by_id
        self.session.add(token)

    async def revoke_family(self, family_id: UUID, *, at: datetime) -> None:
        await self.session.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=at)
        )

    async def revoke_all(self, user_id: UUID, *, at: datetime) -> None:
        await self.session.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=at)
        )

    async def revoke_all_except_family(
        self, user_id: UUID, family_id: UUID, *, at: datetime
    ) -> None:
        await self.session.execute(
            update(RefreshToken)
            .where(
                RefreshToken.user_id == user_id,
                RefreshToken.family_id != family_id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=at)
        )

    async def family_started_at(self, family_id: UUID) -> datetime | None:
        return await self.session.scalar(
            select(func.min(RefreshToken.issued_at)).where(RefreshToken.family_id == family_id)
        )

    async def family_of(self, token_hash: str) -> UUID | None:
        return await self.session.scalar(
            select(RefreshToken.family_id).where(RefreshToken.token_hash == token_hash)
        )
