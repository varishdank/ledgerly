from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Conflict, NotFound
from app.models.finance import Account
from app.models.user import User
from app.repositories.accounts import AccountRepository
from app.schemas.accounts import AccountCreate, AccountRead, AccountUpdate


class AccountService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.accounts = AccountRepository(session)

    async def list(self, user: User, *, include_archived: bool = False) -> list[AccountRead]:
        rows = await self.accounts.list_with_balances(user.id, include_archived=include_archived)
        return [
            AccountRead.from_account(account, balance_minor=balance) for account, balance in rows
        ]

    async def read(self, user: User, account_id: UUID) -> AccountRead:
        account, balance = await self._get(user, account_id)
        return AccountRead.from_account(account, balance_minor=balance)

    async def create(self, user: User, payload: AccountCreate) -> AccountRead:
        try:
            account = await self.accounts.create(
                user_id=user.id,
                name=payload.name,
                account_type=payload.type,
                currency=user.base_currency,
                opening_balance_minor=payload.opening_balance_minor,
                color=payload.color,
            )
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise self._duplicate_name() from exc
        return AccountRead.from_account(account, balance_minor=account.opening_balance_minor)

    async def update(self, user: User, account_id: UUID, payload: AccountUpdate) -> AccountRead:
        account, _ = await self._get(user, account_id)
        if payload.name is not None:
            account.name = payload.name
        if payload.type is not None:
            account.type = payload.type
        if "color" in payload.model_fields_set:
            account.color = payload.color
        account.updated_at = datetime.now(UTC)
        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise self._duplicate_name() from exc
        return await self.read(user, account_id)

    async def set_archived(self, user: User, account_id: UUID, *, archived: bool) -> AccountRead:
        account, _ = await self._get(user, account_id)
        if account.is_archived == archived:
            return await self.read(user, account_id)
        if not archived:
            duplicate = await self.accounts.by_name(user.id, account.name)
            if duplicate is not None and duplicate.id != account.id and not duplicate.is_archived:
                raise self._duplicate_name()
        account.is_archived = archived
        account.updated_at = datetime.now(UTC)
        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise self._duplicate_name() from exc
        return await self.read(user, account_id)

    async def delete(self, user: User, account_id: UUID) -> None:
        account, _ = await self._get(user, account_id)
        if await self.accounts.has_activity(user.id, account_id):
            raise Conflict(
                "Accounts with transactions or import history cannot be deleted. "
                "Archive it instead.",
                code="account_not_empty",
            )
        await self.accounts.delete(account)
        await self.session.commit()

    async def _get(self, user: User, account_id: UUID) -> tuple[Account, int]:
        record = await self.accounts.get_with_balance(user.id, account_id)
        if record is None:
            raise NotFound("Account not found.")
        return record

    @staticmethod
    def _duplicate_name() -> Conflict:
        return Conflict(
            "An active account with this name already exists.",
            code="state_conflict",
            details=[{"field": "name", "code": "duplicate", "message": "Name is already in use."}],
        )
