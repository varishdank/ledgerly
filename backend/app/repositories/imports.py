from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.finance import Transaction
from app.models.imports import ImportBatch, ImportRow


class ImportRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(
        self,
        *,
        user_id: UUID,
        account_id: UUID,
        filename: str,
        content_sha256: str,
        detected_columns: list[str],
        detected_encoding: str,
        detected_delimiter: str,
        has_header: bool,
    ) -> ImportBatch:
        batch = ImportBatch(
            user_id=user_id,
            account_id=account_id,
            filename=filename,
            content_sha256=content_sha256,
            detected_columns=detected_columns,
            detected_encoding=detected_encoding,
            detected_delimiter=detected_delimiter,
            has_header=has_header,
        )
        self.session.add(batch)
        await self.session.flush()
        return batch

    def add_rows(self, rows: list[ImportRow]) -> None:
        self.session.add_all(rows)

    async def get(self, user_id: UUID, batch_id: UUID) -> ImportBatch | None:
        stmt = select(ImportBatch).where(ImportBatch.id == batch_id, ImportBatch.user_id == user_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list_recent(self, user_id: UUID, *, limit: int = 50) -> list[ImportBatch]:
        stmt = (
            select(ImportBatch)
            .where(ImportBatch.user_id == user_id)
            .order_by(ImportBatch.created_at.desc(), ImportBatch.id.desc())
            .limit(limit)
        )
        return list((await self.session.execute(stmt)).scalars())

    async def rows(self, batch_id: UUID) -> list[ImportRow]:
        stmt = (
            select(ImportRow).where(ImportRow.batch_id == batch_id).order_by(ImportRow.row_number)
        )
        return list((await self.session.execute(stmt)).scalars())

    async def rows_page(self, batch_id: UUID, *, page: int, page_size: int) -> list[ImportRow]:
        stmt = (
            select(ImportRow)
            .where(ImportRow.batch_id == batch_id)
            .order_by(ImportRow.row_number)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return list((await self.session.execute(stmt)).scalars())

    async def count_rows(self, batch_id: UUID) -> int:
        stmt = select(func.count()).select_from(ImportRow).where(ImportRow.batch_id == batch_id)
        return int(await self.session.scalar(stmt) or 0)

    async def existing_fingerprints(self, user_id: UUID, fingerprints: set[str]) -> set[str]:
        if not fingerprints:
            return set()
        stmt = select(Transaction.import_fingerprint).where(
            Transaction.user_id == user_id,
            Transaction.import_fingerprint.in_(fingerprints),
        )
        return {row[0] for row in (await self.session.execute(stmt)).all() if row[0]}

    async def mark_updated(self, batch: ImportBatch, when: datetime) -> None:
        batch.updated_at = when


__all__ = ["ImportRepository"]
