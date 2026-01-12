from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Account, Budget, SavingsGoal, User


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, user_id: UUID) -> User | None:
        return await self.session.get(User, user_id)

    async def get_by_email(self, email: str) -> User | None:
        result = await self.session.execute(select(User).where(User.email == email.lower()))
        return result.scalar_one_or_none()

    async def create(
        self,
        *,
        email: str,
        password_hash: str,
        display_name: str,
        base_currency: str,
        timezone: str,
    ) -> User:
        user = User(
            email=email.lower(),
            password_hash=password_hash,
            display_name=display_name,
            base_currency=base_currency,
            timezone=timezone,
        )
        self.session.add(user)
        await self.session.flush()
        return user

    async def has_financial_data(self, user_id: UUID) -> bool:
        for model in (Account, Budget, SavingsGoal):
            found = await self.session.scalar(select(exists().where(model.user_id == user_id)))
            if found:
                return True
        return False

    async def touch_login(self, user: User, at: datetime) -> None:
        user.last_login_at = at
        self.session.add(user)

    async def delete(self, user: User) -> None:
        await self.session.delete(user)
