from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from app.models.enums import CategoryKind
from app.models.finance import Account, Category, Transaction, TransactionTag

SORTS: dict[str, tuple[Any, ...]] = {
    "date": (Transaction.transaction_date.asc(), Transaction.id.asc()),
    "-date": (Transaction.transaction_date.desc(), Transaction.id.desc()),
    "amount": (Transaction.amount_minor.asc(), Transaction.id.asc()),
    "-amount": (Transaction.amount_minor.desc(), Transaction.id.desc()),
    "created": (Transaction.created_at.asc(), Transaction.id.asc()),
    "-created": (Transaction.created_at.desc(), Transaction.id.desc()),
}


@dataclass(slots=True)
class TransactionFilters:
    date_from: date
    date_to: date
    account_ids: list[UUID] = field(default_factory=list)
    category_ids: list[UUID] = field(default_factory=list)
    tag_ids: list[UUID] = field(default_factory=list)
    kind: CategoryKind | None = None
    query: str | None = None
    min_amount_minor: int | None = None
    max_amount_minor: int | None = None


class TransactionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def _conditions(self, user_id: UUID, filters: TransactionFilters) -> list[ColumnElement[bool]]:
        conditions: list[ColumnElement[bool]] = [
            Transaction.user_id == user_id,
            Transaction.deleted_at.is_(None),
            Transaction.transaction_date >= filters.date_from,
            Transaction.transaction_date < filters.date_to,
        ]
        if filters.account_ids:
            conditions.append(Transaction.account_id.in_(filters.account_ids))
        if filters.category_ids:
            conditions.append(Transaction.category_id.in_(filters.category_ids))
        if filters.tag_ids:
            tagged = select(TransactionTag.transaction_id).where(
                TransactionTag.user_id == user_id,
                TransactionTag.tag_id.in_(filters.tag_ids),
            )
            conditions.append(Transaction.id.in_(tagged))
        if filters.kind is not None:
            conditions.append(Transaction.kind == filters.kind)
        if filters.query:
            pattern = f"%{filters.query.lower()}%"
            conditions.append(
                func.lower(Transaction.description).like(pattern)
                | func.lower(func.coalesce(Transaction.notes, "")).like(pattern)
            )
        if filters.min_amount_minor is not None:
            conditions.append(Transaction.amount_minor >= filters.min_amount_minor)
        if filters.max_amount_minor is not None:
            conditions.append(Transaction.amount_minor <= filters.max_amount_minor)
        return conditions

    async def get(
        self, user_id: UUID, transaction_id: UUID, *, include_deleted: bool = False
    ) -> Transaction | None:
        stmt = select(Transaction).where(
            Transaction.id == transaction_id, Transaction.user_id == user_id
        )
        if not include_deleted:
            stmt = stmt.where(Transaction.deleted_at.is_(None))
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list_page(
        self,
        user_id: UUID,
        filters: TransactionFilters,
        *,
        sort: str,
        page: int,
        page_size: int,
    ) -> tuple[list[Transaction], int]:
        conditions = self._conditions(user_id, filters)
        total = await self.session.scalar(
            select(func.count()).select_from(Transaction).where(*conditions)
        )
        stmt = (
            select(Transaction)
            .where(*conditions)
            .order_by(*SORTS[sort])
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        items = list((await self.session.execute(stmt)).scalars())
        return items, int(total or 0)

    async def totals(self, user_id: UUID, filters: TransactionFilters) -> tuple[int, int, int]:
        conditions = self._conditions(user_id, filters)
        income = func.coalesce(
            func.sum(
                case((Transaction.kind == CategoryKind.INCOME, Transaction.amount_minor), else_=0)
            ),
            0,
        )
        expense = func.coalesce(
            func.sum(
                case((Transaction.kind == CategoryKind.EXPENSE, Transaction.amount_minor), else_=0)
            ),
            0,
        )
        row = (
            await self.session.execute(
                select(func.count(Transaction.id), income, expense)
                .select_from(Transaction)
                .where(*conditions)
            )
        ).one()
        return int(row[0] or 0), int(row[1] or 0), int(row[2] or 0)

    async def export_batch(
        self,
        user_id: UUID,
        filters: TransactionFilters,
        *,
        after: tuple[date, UUID] | None,
        limit: int,
    ) -> list[tuple[Transaction, str, str]]:
        # Keyset pagination on (date, id) desc — stable while streaming
        # large exports, unlike OFFSET which drifts as rows are read.
        conditions = self._conditions(user_id, filters)
        if after is not None:
            after_date, after_id = after
            conditions.append(
                or_(
                    Transaction.transaction_date < after_date,
                    and_(
                        Transaction.transaction_date == after_date,
                        Transaction.id < after_id,
                    ),
                )
            )
        stmt = (
            select(Transaction, Account.name, Category.name)
            .join(
                Account,
                and_(
                    Account.id == Transaction.account_id,
                    Account.user_id == Transaction.user_id,
                ),
            )
            .join(
                Category,
                and_(
                    Category.id == Transaction.category_id,
                    Category.user_id == Transaction.user_id,
                ),
            )
            .where(*conditions)
            .order_by(Transaction.transaction_date.desc(), Transaction.id.desc())
            .limit(limit)
        )
        rows = (await self.session.execute(stmt)).all()
        return [(row[0], row[1], row[2]) for row in rows]

    async def create(
        self,
        *,
        user_id: UUID,
        account_id: UUID,
        category_id: UUID,
        kind: CategoryKind,
        amount_minor: int,
        transaction_date: date,
        description: str,
        notes: str | None,
    ) -> Transaction:
        transaction = Transaction(
            user_id=user_id,
            account_id=account_id,
            category_id=category_id,
            kind=kind,
            amount_minor=amount_minor,
            transaction_date=transaction_date,
            description=description,
            notes=notes,
        )
        self.session.add(transaction)
        await self.session.flush()
        return transaction

    async def soft_delete(self, transaction: Transaction) -> datetime:
        deleted_at = datetime.now(UTC)
        transaction.deleted_at = deleted_at
        await self.session.flush()
        return deleted_at
