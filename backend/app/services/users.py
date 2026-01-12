from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import BadRequest, Conflict
from app.core.security import verify_password
from app.models.user import User
from app.repositories.users import UserRepository
from app.schemas.auth import UserRead, UserUpdate


class UserService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.users = UserRepository(session)

    async def read(self, user: User) -> UserRead:
        has_data = await self.users.has_financial_data(user.id)
        return UserRead.from_user(user, has_financial_data=has_data)

    async def update(self, user: User, payload: UserUpdate) -> UserRead:
        if payload.base_currency is not None and payload.base_currency != user.base_currency:
            if await self.users.has_financial_data(user.id):
                raise Conflict(
                    "Currency cannot be changed after financial data exists.",
                    code="currency_locked",
                )
            user.base_currency = payload.base_currency

        if payload.display_name is not None:
            user.display_name = payload.display_name
        if payload.timezone is not None:
            user.timezone = payload.timezone

        await self.session.commit()
        await self.session.refresh(user)
        return await self.read(user)

    async def delete(self, user: User, password: str) -> None:
        if not verify_password(password, user.password_hash):
            raise BadRequest(
                "Password is incorrect.",
                code="invalid_credentials",
                details=[{"field": "password", "code": "invalid", "message": "Incorrect"}],
            )
        await self.users.delete(user)
        await self.session.commit()
