from __future__ import annotations

import csv
import io
from collections.abc import AsyncIterator
from datetime import date
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Unprocessable
from app.models.user import User
from app.repositories.tags import TagRepository
from app.repositories.transactions import TransactionFilters, TransactionRepository

MAX_EXPORT_ROWS = 50_000
BATCH_SIZE = 500
HEADER = (
    "transaction_id",
    "date",
    "account",
    "category",
    "kind",
    "amount",
    "currency",
    "description",
    "notes",
    "tags",
)


def _safe(value: str) -> str:
    """Neutralise spreadsheet formula prefixes."""
    if value and value[0] in "=+-@":
        return f"'{value}"
    return value


def _row(values: list[str]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow([_safe(value) for value in values])
    return buffer.getvalue()


class ExportService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.transactions = TransactionRepository(session)
        self.tags = TagRepository(session)

    async def count(self, user: User, filters: TransactionFilters) -> int:
        count, _, _ = await self.transactions.totals(user.id, filters)
        if count > MAX_EXPORT_ROWS:
            raise Unprocessable(
                f"Export is limited to {MAX_EXPORT_ROWS:,} transactions. Narrow the filters.",
                code="export_too_large",
            )
        return count

    async def stream(self, user: User, filters: TransactionFilters) -> AsyncIterator[str]:
        yield "\ufeff"
        yield _row(list(HEADER))

        after: tuple[date, UUID] | None = None
        while True:
            batch = await self.transactions.export_batch(
                user.id, filters, after=after, limit=BATCH_SIZE
            )
            if not batch:
                break
            links = await self.tags.links_for([transaction.id for transaction, _, _ in batch])
            for transaction, account_name, category_name in batch:
                tag_names = [tag.name for tag in links.get(transaction.id, [])]
                yield _row(
                    [
                        str(transaction.id),
                        transaction.transaction_date.isoformat(),
                        account_name,
                        category_name,
                        transaction.kind.value,
                        f"{transaction.amount_minor / 100:.2f}",
                        user.base_currency,
                        transaction.description,
                        transaction.notes or "",
                        "|".join(tag_names),
                    ]
                )
            last, _, _ = batch[-1]
            after = (last.transaction_date, last.id)
            if len(batch) < BATCH_SIZE:
                break


__all__ = ["MAX_EXPORT_ROWS", "ExportService"]
