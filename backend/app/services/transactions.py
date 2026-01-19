from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFound, Unprocessable
from app.core.time import user_today
from app.models.finance import Account, Category, Tag, Transaction
from app.models.user import User
from app.repositories.accounts import AccountRepository
from app.repositories.categories import CategoryRepository
from app.repositories.tags import TagRepository
from app.repositories.transactions import TransactionFilters, TransactionRepository
from app.schemas.transactions import (
    AccountRef,
    CategoryRef,
    TagRef,
    TransactionCreate,
    TransactionDeleteResponse,
    TransactionListResponse,
    TransactionMeta,
    TransactionRead,
    TransactionTotals,
    TransactionUpdate,
)

UNDO_WINDOW = timedelta(seconds=10)


class TransactionService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.transactions = TransactionRepository(session)
        self.accounts = AccountRepository(session)
        self.categories = CategoryRepository(session)
        self.tags = TagRepository(session)

    async def search(
        self,
        user: User,
        filters: TransactionFilters,
        *,
        sort: str,
        page: int,
        page_size: int,
    ) -> TransactionListResponse:
        items, total = await self.transactions.list_page(
            user.id, filters, sort=sort, page=page, page_size=page_size
        )
        count, income, expense = await self.transactions.totals(user.id, filters)
        reads = await self._read_many(user, items)
        return TransactionListResponse(
            items=reads,
            meta=TransactionMeta(
                page=page,
                page_size=page_size,
                total=total,
                total_pages=(total + page_size - 1) // page_size,
            ),
            totals=TransactionTotals(
                count=count,
                income_minor=income,
                expense_minor=expense,
                net_minor=income - expense,
            ),
        )

    async def read(self, user: User, transaction_id: UUID) -> TransactionRead:
        transaction = await self.transactions.get(user.id, transaction_id)
        if transaction is None:
            raise NotFound("Transaction not found.")
        reads = await self._read_many(user, [transaction])
        return reads[0]

    async def create(self, user: User, payload: TransactionCreate) -> TransactionRead:
        account = await self._resolve_account(user, payload.account_id)
        category = await self._resolve_category(user, payload.category_id)
        self._check_date(user, payload.transaction_date)
        await self._resolve_tags(user, payload.tag_ids)

        transaction = await self.transactions.create(
            user_id=user.id,
            account_id=account.id,
            category_id=category.id,
            kind=category.kind,
            amount_minor=payload.amount_minor,
            transaction_date=payload.transaction_date,
            description=payload.description,
            notes=payload.notes,
        )
        await self.tags.replace_links(transaction.id, user.id, payload.tag_ids)
        await self.session.commit()
        return await self.read(user, transaction.id)

    async def update(
        self, user: User, transaction_id: UUID, payload: TransactionUpdate
    ) -> TransactionRead:
        transaction = await self.transactions.get(user.id, transaction_id)
        if transaction is None:
            raise NotFound("Transaction not found.")

        provided = payload.model_fields_set
        required = ("account_id", "category_id", "amount_minor", "transaction_date", "description")
        for name in required:
            if name in provided and getattr(payload, name) is None:
                raise Unprocessable(
                    f"{name.replace('_', ' ').capitalize()} cannot be null.",
                    details=[
                        {
                            "field": name,
                            "code": "required",
                            "message": "This field cannot be null.",
                        }
                    ],
                )
        if "tag_ids" in provided and payload.tag_ids is None:
            raise Unprocessable(
                "Tag IDs cannot be null.",
                details=[
                    {"field": "tag_ids", "code": "required", "message": "Send a list of tag IDs."}
                ],
            )

        if payload.account_id is not None:
            account = await self._resolve_account(user, payload.account_id)
            transaction.account_id = account.id

        if payload.category_id is not None:
            category = await self._resolve_category(user, payload.category_id)
            transaction.category_id = category.id
            transaction.kind = category.kind
        if payload.amount_minor is not None:
            transaction.amount_minor = payload.amount_minor
        if payload.transaction_date is not None:
            self._check_date(user, payload.transaction_date)
            transaction.transaction_date = payload.transaction_date
        if payload.description is not None:
            transaction.description = payload.description.strip()
        if "notes" in provided:
            transaction.notes = payload.notes
        if payload.tag_ids is not None:
            await self._resolve_tags(user, payload.tag_ids)
            await self.tags.replace_links(transaction.id, user.id, payload.tag_ids)

        transaction.updated_at = datetime.now(UTC)
        await self.session.commit()
        return await self.read(user, transaction.id)

    async def delete(self, user: User, transaction_id: UUID) -> TransactionDeleteResponse:
        transaction = await self.transactions.get(user.id, transaction_id, include_deleted=True)
        if transaction is None:
            raise NotFound("Transaction not found.")
        deleted_at = transaction.deleted_at
        if deleted_at is None:
            deleted_at = await self.transactions.soft_delete(transaction)
            await self.session.commit()
        return TransactionDeleteResponse(
            id=transaction.id,
            deleted_at=deleted_at,
            undo_expires_at=deleted_at + UNDO_WINDOW,
        )

    async def restore(self, user: User, transaction_id: UUID) -> TransactionRead:
        transaction = await self.transactions.get(user.id, transaction_id, include_deleted=True)
        if transaction is None:
            raise NotFound("Transaction not found.")
        if transaction.deleted_at is not None:
            transaction.deleted_at = None
            transaction.updated_at = datetime.now(UTC)
            await self.session.commit()
        return await self.read(user, transaction_id)

    async def _read_many(self, user: User, items: list[Transaction]) -> list[TransactionRead]:
        accounts = await self.accounts.get_many(user.id, {item.account_id for item in items})
        categories = await self.categories.get_many(user.id, {item.category_id for item in items})
        tags = await self.tags.links_for([item.id for item in items])
        reads: list[TransactionRead] = []
        for item in items:
            account = accounts.get(item.account_id)
            category = categories.get(item.category_id)
            if account is None or category is None:
                continue
            reads.append(self._to_read(item, account, category, tags.get(item.id, [])))
        return reads

    @staticmethod
    def _to_read(
        item: Transaction, account: Account, category: Category, tags: list[Tag]
    ) -> TransactionRead:
        return TransactionRead(
            id=item.id,
            transaction_date=item.transaction_date,
            kind=item.kind,
            amount_minor=item.amount_minor,
            description=item.description,
            notes=item.notes,
            account=AccountRef(id=account.id, name=account.name, type=account.type),
            category=CategoryRef(
                id=category.id,
                name=category.name,
                color=category.color,
                is_archived=category.is_archived,
            ),
            tags=[TagRef(id=tag.id, name=tag.name, color=tag.color) for tag in tags],
            created_at=item.created_at,
            updated_at=item.updated_at,
        )

    async def _resolve_account(self, user: User, account_id: UUID) -> Account:
        account = await self.accounts.get(user.id, account_id)
        if account is None:
            raise NotFound("Account not found.")
        if account.is_archived:
            raise Unprocessable(
                "Archived accounts cannot receive new transactions.",
                details=[
                    {
                        "field": "account_id",
                        "code": "archived",
                        "message": "Choose an active account.",
                    }
                ],
            )
        return account

    async def _resolve_category(self, user: User, category_id: UUID) -> Category:
        category = await self.categories.get(user.id, category_id)
        if category is None:
            raise NotFound("Category not found.")
        if category.is_archived:
            raise Unprocessable(
                "Archived categories cannot be used for new transactions.",
                details=[
                    {
                        "field": "category_id",
                        "code": "archived",
                        "message": "Choose an active category.",
                    }
                ],
            )
        return category

    async def _resolve_tags(self, user: User, tag_ids: list[UUID]) -> dict[UUID, Tag]:
        unique = set(tag_ids)
        found = await self.tags.get_many(user.id, unique)
        missing = unique - found.keys()
        if missing:
            raise NotFound("One or more tags were not found.")
        return found

    @staticmethod
    def _check_date(user: User, value: date) -> None:
        if value > user_today(user.timezone):
            raise Unprocessable(
                "Transaction date cannot be in the future.",
                details=[
                    {
                        "field": "transaction_date",
                        "code": "future_date",
                        "message": "Choose today or an earlier date.",
                    }
                ],
            )


__all__ = ["TransactionFilters", "TransactionService"]
