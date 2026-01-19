from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import case, exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import AccountType, CategoryKind
from app.models.finance import Account, Transaction
from app.models.imports import ImportBatch

_signed_amount = case(
    (Transaction.kind == CategoryKind.INCOME, Transaction.amount_minor),
    else_=-Transaction.amount_minor,
)


class AccountRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def _balance_query(self, user_id: UUID) -> Any:
        balance = func.coalesce(func.sum(_signed_amount), 0)
        return (
            select(Account, (Account.opening_balance_minor + balance).label("balance_minor"))
            .outerjoin(
                Transaction,
                (Transaction.account_id == Account.id)
                & (Transaction.user_id == Account.user_id)
                & Transaction.deleted_at.is_(None),
            )
            .where(Account.user_id == user_id)
            .group_by(Account.id)
        )

    async def list_with_balances(
        self, user_id: UUID, *, include_archived: bool = False
    ) -> list[tuple[Account, int]]:
        stmt = self._balance_query(user_id).order_by(
            Account.is_archived, Account.created_at, Account.name
        )
        if not include_archived:
            stmt = stmt.where(Account.is_archived.is_(False))
        rows = (await self.session.execute(stmt)).all()
        return [(account, int(balance)) for account, balance in rows]

    async def get_with_balance(self, user_id: UUID, account_id: UUID) -> tuple[Account, int] | None:
        stmt = self._balance_query(user_id).where(Account.id == account_id)
        row = (await self.session.execute(stmt)).first()
        if row is None:
            return None
        account, balance = row
        return account, int(balance)

    async def get(self, user_id: UUID, account_id: UUID) -> Account | None:
        stmt = select(Account).where(Account.id == account_id, Account.user_id == user_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def get_many(self, user_id: UUID, account_ids: set[UUID]) -> dict[UUID, Account]:
        if not account_ids:
            return {}
        stmt = select(Account).where(Account.user_id == user_id, Account.id.in_(account_ids))
        return {account.id: account for account in (await self.session.execute(stmt)).scalars()}

    async def by_name(self, user_id: UUID, name: str) -> Account | None:
        stmt = select(Account).where(
            Account.user_id == user_id,
            Account.is_archived.is_(False),
            func.lower(Account.name) == name.lower(),
        )
        return (await self.session.execute(stmt)).scalars().first()

    async def create(
        self,
        *,
        user_id: UUID,
        name: str,
        account_type: AccountType,
        currency: str,
        opening_balance_minor: int,
        color: str | None,
    ) -> Account:
        account = Account(
            user_id=user_id,
            name=name,
            type=account_type,
            currency=currency,
            opening_balance_minor=opening_balance_minor,
            color=color,
        )
        self.session.add(account)
        await self.session.flush()
        return account

    async def has_activity(self, user_id: UUID, account_id: UUID) -> bool:
        has_transactions = await self.session.scalar(
            select(
                exists().where(
                    Transaction.account_id == account_id,
                    Transaction.user_id == user_id,
                )
            )
        )
        if has_transactions:
            return True
        has_imports = await self.session.scalar(
            select(
                exists().where(
                    ImportBatch.account_id == account_id,
                    ImportBatch.user_id == user_id,
                )
            )
        )
        return bool(has_imports)

    async def delete(self, account: Account) -> None:
        await self.session.delete(account)
