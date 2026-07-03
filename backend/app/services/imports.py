from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from uuid import UUID, uuid4

from sqlalchemy import insert, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.csv import (
    MAX_FILE_BYTES,
    MAX_ROWS,
    PREVIEW_ROWS,
    DetectedFile,
    ParsedRow,
    fingerprint_for,
    is_supported_extension,
    parse_amount_value,
    parse_csv,
    parse_date_value,
    suggest_mapping,
)
from app.core.errors import Conflict, NotFound, PayloadTooLarge, Unprocessable, UnsupportedMediaType
from app.core.time import user_today
from app.models.enums import CategoryKind, ImportRowStatus, ImportStatus
from app.models.finance import Account, Category, Transaction
from app.models.imports import ImportBatch, ImportRow
from app.models.user import User
from app.repositories.accounts import AccountRepository
from app.repositories.categories import CategoryRepository
from app.repositories.imports import ImportRepository
from app.schemas.imports import (
    DetectedFileRead,
    ImportBatchRead,
    ImportBatchSummary,
    ImportCommitResponse,
    ImportDetailResponse,
    ImportRowDetail,
    ImportRowPreview,
    ImportRowsMeta,
    ImportUndoResponse,
    MappingInput,
    SuggestedMapping,
)
from app.schemas.transactions import AccountRef

ALLOWED_CONTENT_TYPES = {
    "",
    "application/csv",
    "application/octet-stream",
    "application/vnd.ms-excel",
    "text/csv",
    "text/plain",
}


@dataclass(slots=True)
class _Candidate:
    parsed_date: date | None = None
    description: str | None = None
    amount_minor: int | None = None
    kind: CategoryKind | None = None
    category: Category | None = None
    fingerprint: str | None = None
    errors: list[dict[str, str]] = field(default_factory=list)


class ImportService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.imports = ImportRepository(session)
        self.accounts = AccountRepository(session)
        self.categories = CategoryRepository(session)

    async def upload(
        self,
        user: User,
        *,
        account_id: UUID,
        filename: str,
        data: bytes,
        content_type: str | None,
        encoding: str | None,
        delimiter: str | None,
    ) -> ImportBatchRead:
        account = await self._resolve_account(user, account_id)
        safe_name = Path(filename or "import.csv").name[:255] or "import.csv"
        if not is_supported_extension(safe_name):
            raise UnsupportedMediaType("Upload a .csv or .txt file.")
        if content_type and content_type.split(";")[0].strip().lower() not in ALLOWED_CONTENT_TYPES:
            raise UnsupportedMediaType("Upload a CSV file.")
        if len(data) > MAX_FILE_BYTES:
            raise PayloadTooLarge("The file is larger than 5 MB.")
        if not data:
            raise Unprocessable(
                "The file is empty.",
                details=[
                    {"field": "file", "code": "empty", "message": "Choose a non-empty CSV file."}
                ],
            )

        detected, parsed_rows = parse_csv(data, encoding=encoding, delimiter=delimiter)
        suggestion = suggest_mapping(detected, parsed_rows[:PREVIEW_ROWS])

        batch = await self.imports.create(
            user_id=user.id,
            account_id=account.id,
            filename=safe_name,
            content_sha256=hashlib.sha256(data).hexdigest(),
            detected_columns=detected.columns,
            detected_encoding=detected.encoding,
            detected_delimiter=detected.delimiter,
            has_header=detected.has_header,
        )
        rows = [
            ImportRow(
                batch_id=batch.id,
                row_number=row.row_number,
                raw=row.raw,
                status=ImportRowStatus.INVALID,
                errors=[],
            )
            for row in parsed_rows
        ]
        self.imports.add_rows(rows)
        batch.row_count = len(rows)
        await self.session.flush()

        await self._normalize(user, batch, rows, suggestion)
        batch.updated_at = datetime.now(UTC)
        await self.session.commit()

        return self._read_batch(user, batch, account, rows)

    async def list_history(self, user: User) -> list[ImportBatchSummary]:
        batches = await self.imports.list_recent(user.id)
        accounts = await self.accounts.get_many(user.id, {batch.account_id for batch in batches})
        summaries: list[ImportBatchSummary] = []
        for batch in batches:
            account = accounts.get(batch.account_id)
            if account is None:
                continue
            summaries.append(
                ImportBatchSummary(
                    id=batch.id,
                    status=batch.status,
                    account=AccountRef(id=account.id, name=account.name, type=account.type),
                    filename=batch.filename,
                    row_count=batch.row_count,
                    imported_count=batch.imported_count,
                    duplicate_count=batch.duplicate_count,
                    error_count=batch.error_count,
                    created_at=batch.created_at,
                    committed_at=batch.committed_at,
                    undone_at=batch.undone_at,
                )
            )
        return summaries

    async def detail(
        self,
        user: User,
        batch_id: UUID,
        *,
        rows_page: int,
        rows_page_size: int,
    ) -> ImportDetailResponse:
        batch = await self._resolve_batch(user, batch_id)
        account = await self.accounts.get(user.id, batch.account_id)
        if account is None:
            raise NotFound("Import batch not found.")
        rows = await self.imports.rows(batch.id)
        total = len(rows)
        start = (rows_page - 1) * rows_page_size
        page_rows = rows[start : start + rows_page_size]
        base = self._read_batch(user, batch, account, rows)
        return ImportDetailResponse(
            **base.model_dump(),
            rows=[self._row_detail(row) for row in page_rows],
            rows_meta=ImportRowsMeta(
                page=rows_page,
                page_size=rows_page_size,
                total=total,
                total_pages=(total + rows_page_size - 1) // rows_page_size,
            ),
        )

    async def apply_mapping(
        self, user: User, batch_id: UUID, mapping: MappingInput
    ) -> ImportBatchRead:
        batch = await self._resolve_batch(user, batch_id)
        if batch.status in {ImportStatus.COMMITTED, ImportStatus.FAILED}:
            raise Conflict(
                "This import has already been committed.",
                code="state_conflict",
            )
        self._validate_mapping(batch, mapping)
        if mapping.default_category_id is not None:
            category = await self.categories.get(user.id, mapping.default_category_id)
            if category is None:
                raise NotFound("Category not found.")
            if category.is_archived:
                raise Unprocessable(
                    "Archived categories cannot be used as an import fallback.",
                    details=[
                        {
                            "field": "default_category_id",
                            "code": "archived",
                            "message": "Choose an active category.",
                        }
                    ],
                )

        rows = await self.imports.rows(batch.id)
        await self._normalize(user, batch, rows, mapping)

        effective = mapping.model_copy(
            update={
                "sign_convention": (
                    "debit_credit"
                    if mapping.debit and mapping.credit
                    else (
                        "signed"
                        if mapping.sign_convention == "debit_credit"
                        else mapping.sign_convention
                    )
                )
            }
        )
        batch.column_mapping = effective.model_dump(mode="json")
        batch.status = ImportStatus.MAPPED
        batch.updated_at = datetime.now(UTC)
        await self.session.commit()
        account = await self.accounts.get(user.id, batch.account_id)
        if account is None:
            raise NotFound("Import batch not found.")
        return self._read_batch(user, batch, account, rows)

    async def commit(self, user: User, batch_id: UUID) -> ImportCommitResponse:
        batch = await self._resolve_batch(user, batch_id)
        if batch.status == ImportStatus.COMMITTED:
            raise Conflict(
                "This import has already been committed.",
                code="import_already_committed",
            )
        if batch.status is not ImportStatus.MAPPED:
            raise Unprocessable(
                "Validate a column mapping before committing.",
                code="import_not_mapped",
            )

        rows = await self.imports.rows(batch.id)
        imported = 0
        duplicates = 0
        errors = 0
        now = datetime.now(UTC)

        existing = await self.imports.existing_fingerprints(
            user.id,
            {
                row.normalized["fingerprint"]
                for row in rows
                if row.status == ImportRowStatus.VALID
                and row.normalized
                and row.normalized.get("fingerprint")
            },
        )

        pending: list[tuple[ImportRow, dict[str, object]]] = []
        for row in rows:
            if row.status == ImportRowStatus.INVALID:
                errors += 1
                continue
            if row.status == ImportRowStatus.IMPORTED:
                imported += 1
                continue
            normalized = row.normalized or {}
            fingerprint = normalized.get("fingerprint")
            if row.status == ImportRowStatus.DUPLICATE or (
                fingerprint is not None and fingerprint in existing
            ):
                row.status = ImportRowStatus.DUPLICATE
                duplicates += 1
                continue
            pending.append((row, self._transaction_values(user, batch, normalized)))

        # Bulk-insert in chunks with client-generated ids. If a concurrent
        # import wins a fingerprint race the chunk savepoint rolls back and
        # we retry row by row so only the true duplicates are skipped.
        duplicate_errors = [
            {
                "field": "row",
                "code": "duplicate",
                "message": "A matching transaction already exists.",
            }
        ]
        for start in range(0, len(pending), 500):
            chunk = pending[start : start + 500]
            try:
                async with self.session.begin_nested():
                    await self.session.execute(insert(Transaction), [values for _, values in chunk])
            except IntegrityError:
                for row, values in chunk:
                    try:
                        async with self.session.begin_nested():
                            await self.session.execute(insert(Transaction).values(**values))
                    except IntegrityError:
                        row.status = ImportRowStatus.DUPLICATE
                        row.errors = duplicate_errors
                        duplicates += 1
                        continue
                    row.status = ImportRowStatus.IMPORTED
                    row.transaction_id = values["id"]  # type: ignore[assignment]
                    imported += 1
                continue
            for row, values in chunk:
                row.status = ImportRowStatus.IMPORTED
                row.transaction_id = values["id"]  # type: ignore[assignment]
                imported += 1

        batch.status = ImportStatus.COMMITTED
        batch.imported_count = imported
        batch.duplicate_count = duplicates
        batch.error_count = errors
        batch.committed_at = now
        batch.updated_at = now
        batch.undone_at = None
        await self.session.commit()

        return ImportCommitResponse(
            id=batch.id,
            status=batch.status,
            row_count=batch.row_count,
            imported_count=imported,
            duplicate_count=duplicates,
            error_count=errors,
            committed_at=batch.committed_at,
            undone_at=batch.undone_at,
        )

    async def undo(self, user: User, batch_id: UUID) -> ImportUndoResponse:
        batch = await self._resolve_batch(user, batch_id)
        if batch.status is not ImportStatus.COMMITTED or batch.undone_at is not None:
            raise Conflict(
                "Only a committed, not-yet-undone import can be undone.",
                code="state_conflict",
            )
        now = datetime.now(UTC)
        result = await self.session.execute(
            update(Transaction)
            .where(
                Transaction.user_id == user.id,
                Transaction.import_batch_id == batch.id,
                Transaction.deleted_at.is_(None),
            )
            .values(deleted_at=now, import_fingerprint=None, updated_at=now)
        )
        undone = int(getattr(result, "rowcount", 0) or 0)
        batch.undone_at = now
        batch.updated_at = now
        await self.session.commit()
        return ImportUndoResponse(
            id=batch.id,
            status=batch.status,
            undone_count=undone,
            undone_at=batch.undone_at,
        )

    @staticmethod
    def _transaction_values(
        user: User, batch: ImportBatch, normalized: dict[str, object]
    ) -> dict[str, object]:
        # Client-generated id: bulk inserts can't rely on RETURNING order.
        return {
            "id": uuid4(),
            "user_id": user.id,
            "account_id": batch.account_id,
            "category_id": UUID(str(normalized["category_id"])),
            "kind": CategoryKind(str(normalized["kind"])),
            "amount_minor": int(str(normalized["amount_minor"])),
            "transaction_date": date.fromisoformat(str(normalized["date"])),
            "description": str(normalized["description"]),
            "import_batch_id": batch.id,
            "import_fingerprint": normalized.get("fingerprint"),
        }

    async def _normalize(
        self,
        user: User,
        batch: ImportBatch,
        rows: list[ImportRow],
        mapping: MappingInput | SuggestedMapping,
    ) -> None:
        categories = await self.categories.list_for_user(user.id, include_archived=False)
        by_name: dict[str, list[Category]] = {}
        for category in categories:
            by_name.setdefault(category.name.lower(), []).append(category)
        default: Category | None = None
        default_id = getattr(mapping, "default_category_id", None)
        if default_id is not None:
            default = next(
                (category for category in categories if category.id == default_id),
                None,
            )

        candidates: list[_Candidate] = []
        for row in rows:
            candidates.append(
                self._parse_row(
                    row.raw,
                    mapping,
                    categories,
                    by_name,
                    default,
                    user,
                    batch.account_id,
                )
            )

        fingerprints = {
            candidate.fingerprint
            for candidate in candidates
            if candidate.fingerprint is not None and not candidate.errors
        }
        existing = await self.imports.existing_fingerprints(user.id, fingerprints)
        seen: set[str] = set()

        duplicates = 0
        errors = 0
        for row, candidate in zip(rows, candidates, strict=True):
            row.normalized = {
                "date": candidate.parsed_date.isoformat() if candidate.parsed_date else None,
                "description": candidate.description,
                "amount_minor": candidate.amount_minor,
                "kind": candidate.kind.value if candidate.kind else None,
                "category_id": str(candidate.category.id) if candidate.category else None,
                "category_name": candidate.category.name if candidate.category else None,
                "fingerprint": candidate.fingerprint,
            }
            row.errors = candidate.errors
            if candidate.errors:
                row.status = ImportRowStatus.INVALID
                errors += 1
            elif candidate.fingerprint and (
                candidate.fingerprint in existing or candidate.fingerprint in seen
            ):
                row.status = ImportRowStatus.DUPLICATE
                duplicates += 1
            else:
                row.status = ImportRowStatus.VALID
            if candidate.fingerprint:
                seen.add(candidate.fingerprint)

        batch.row_count = len(rows)
        batch.duplicate_count = duplicates
        batch.error_count = errors

    def _parse_row(
        self,
        raw: dict[str, str],
        mapping: MappingInput | SuggestedMapping,
        categories: list[Category],
        by_name: dict[str, list[Category]],
        default: Category | None,
        user: User,
        account_id: UUID,
    ) -> _Candidate:
        candidate = _Candidate()
        if mapping.date:
            candidate.parsed_date = parse_date_value(raw.get(mapping.date, ""), mapping.date_format)
            if candidate.parsed_date is None:
                candidate.errors.append(
                    {
                        "field": "date",
                        "code": "invalid_date",
                        "message": f"Does not match {mapping.date_format}.",
                    }
                )
            elif candidate.parsed_date > user_today(user.timezone):
                candidate.errors.append(
                    {
                        "field": "date",
                        "code": "future_date",
                        "message": "The date is in the future.",
                    }
                )
        else:
            candidate.errors.append(
                {
                    "field": "date",
                    "code": "required",
                    "message": "Map a date column.",
                }
            )

        if mapping.description:
            description = raw.get(mapping.description, "").strip()
            if not description:
                candidate.errors.append(
                    {
                        "field": "description",
                        "code": "required",
                        "message": "Add a description.",
                    }
                )
            elif len(description) > 200:
                candidate.errors.append(
                    {
                        "field": "description",
                        "code": "too_long",
                        "message": "Descriptions are limited to 200 characters.",
                    }
                )
            else:
                candidate.description = description
        else:
            candidate.errors.append(
                {
                    "field": "description",
                    "code": "required",
                    "message": "Map a description column.",
                }
            )

        amount, kind = self._read_amount(raw, mapping, candidate)
        if not candidate.errors or amount is not None:
            candidate.amount_minor = amount
            candidate.kind = kind

        if mapping.category:
            value = raw.get(mapping.category, "").strip()
            if value:
                matches = by_name.get(value.lower(), [])
                if matches:
                    category = next(
                        (item for item in matches if item.kind == candidate.kind),
                        matches[0],
                    )
                    candidate.category = category
                    candidate.kind = category.kind

        # Unmatched category text (e.g. Monzo's "General") falls back to
        # Other / Other Income rather than failing the row.
        if candidate.category is None and candidate.kind is not None:
            candidate.category = self._fallback(categories, by_name, default, candidate.kind)
            if candidate.category is None:
                candidate.errors.append(
                    {
                        "field": "category",
                        "code": "missing",
                        "message": "No category is available for this row.",
                    }
                )

        if (
            not candidate.errors
            and candidate.parsed_date
            and candidate.description
            and candidate.amount_minor
        ):
            candidate.fingerprint = fingerprint_for(
                account_id,
                candidate.parsed_date,
                candidate.amount_minor,
                candidate.description,
            )
        return candidate

    @staticmethod
    def _read_amount(
        raw: dict[str, str],
        mapping: MappingInput | SuggestedMapping,
        candidate: _Candidate,
    ) -> tuple[int | None, CategoryKind | None]:
        if mapping.amount:
            value = parse_amount_value(raw.get(mapping.amount, ""), mapping.decimal_separator)
            if value is None:
                candidate.errors.append(
                    {
                        "field": "amount",
                        "code": "invalid_amount",
                        "message": "Could not read a valid amount.",
                    }
                )
                return None, None
            if value == 0:
                candidate.errors.append(
                    {
                        "field": "amount",
                        "code": "zero",
                        "message": "Amounts must be greater than zero.",
                    }
                )
                return None, None
            if mapping.sign_convention == "negative_is_expense":
                return abs(value), CategoryKind.EXPENSE
            if value < 0:
                return -value, CategoryKind.EXPENSE
            return value, CategoryKind.INCOME

        if not mapping.debit or not mapping.credit:
            candidate.errors.append(
                {
                    "field": "amount",
                    "code": "required",
                    "message": "Map an amount column or a debit and credit column pair.",
                }
            )
            return None, None

        debit = parse_amount_value(raw.get(mapping.debit, ""), mapping.decimal_separator) or 0
        credit = parse_amount_value(raw.get(mapping.credit, ""), mapping.decimal_separator) or 0
        debit = abs(debit)
        credit = abs(credit)
        if debit and credit:
            candidate.errors.append(
                {
                    "field": "amount",
                    "code": "ambiguous",
                    "message": "A row cannot have both a debit and a credit amount.",
                }
            )
            return None, None
        if debit:
            return debit, CategoryKind.EXPENSE
        if credit:
            return credit, CategoryKind.INCOME
        candidate.errors.append(
            {
                "field": "amount",
                "code": "zero",
                "message": "Amounts must be greater than zero.",
            }
        )
        return None, None

    @staticmethod
    def _fallback(
        categories: list[Category],
        by_name: dict[str, list[Category]],
        default: Category | None,
        kind: CategoryKind,
    ) -> Category | None:
        if default is not None and default.kind == kind:
            return default
        preferred = "other" if kind is CategoryKind.EXPENSE else "other income"
        for candidate in by_name.get(preferred, []):
            if candidate.kind == kind:
                return candidate
        return next((category for category in categories if category.kind == kind), None)

    def _read_batch(
        self,
        user: User,
        batch: ImportBatch,
        account: Account,
        rows: list[ImportRow],
    ) -> ImportBatchRead:
        detected = DetectedFileRead(
            encoding=batch.detected_encoding or "utf-8",
            delimiter=batch.detected_delimiter or ",",
            has_header=batch.has_header if batch.has_header is not None else True,
            columns=batch.detected_columns or [],
        )
        parsed_rows = [
            ParsedRow(row_number=row.row_number, raw=row.raw) for row in rows[:PREVIEW_ROWS]
        ]
        suggestion = suggest_mapping(
            DetectedFile(
                encoding=detected.encoding,
                delimiter=detected.delimiter,
                has_header=detected.has_header,
                columns=detected.columns,
            ),
            parsed_rows,
        )
        mapping = batch.column_mapping or None
        if mapping is None:
            used = {
                suggestion.date,
                suggestion.description,
                suggestion.amount,
                suggestion.debit,
                suggestion.credit,
                suggestion.category,
            }
        else:
            used = {
                mapping.get("date"),
                mapping.get("description"),
                mapping.get("amount"),
                mapping.get("debit"),
                mapping.get("credit"),
                mapping.get("category"),
            }
        warnings = [
            f"Column `{column}` is ignored." for column in detected.columns if column not in used
        ]
        return ImportBatchRead(
            id=batch.id,
            status=batch.status,
            account=AccountRef(id=account.id, name=account.name, type=account.type),
            filename=batch.filename,
            file_sha256=batch.content_sha256,
            detected=detected,
            suggested_mapping=suggestion,
            mapping=mapping,
            row_count=batch.row_count,
            valid_count=sum(1 for row in rows if row.status == ImportRowStatus.VALID),
            invalid_count=sum(1 for row in rows if row.status == ImportRowStatus.INVALID),
            duplicate_count=sum(1 for row in rows if row.status == ImportRowStatus.DUPLICATE),
            imported_count=sum(1 for row in rows if row.status == ImportRowStatus.IMPORTED),
            error_count=sum(1 for row in rows if row.status == ImportRowStatus.INVALID),
            preview=[self._preview(row) for row in rows[:PREVIEW_ROWS]],
            warnings=warnings,
            created_at=batch.created_at,
            committed_at=batch.committed_at,
            undone_at=batch.undone_at,
        )

    @staticmethod
    def _preview(row: ImportRow) -> ImportRowPreview:
        normalized = row.normalized or {}
        return ImportRowPreview(
            row_number=row.row_number,
            status=row.status,
            date=normalized.get("date"),
            description=normalized.get("description"),
            amount_minor=normalized.get("amount_minor"),
            kind=normalized.get("kind"),
            category_name=normalized.get("category_name"),
            duplicate=row.status == ImportRowStatus.DUPLICATE,
            errors=row.errors or [],
        )

    @staticmethod
    def _row_detail(row: ImportRow) -> ImportRowDetail:
        preview = ImportService._preview(row)
        return ImportRowDetail(
            **preview.model_dump(),
            raw=row.raw,
            normalized=row.normalized,
        )

    def _validate_mapping(self, batch: ImportBatch, mapping: MappingInput) -> None:
        columns = set(batch.detected_columns or [])
        selected = {
            "date": mapping.date,
            "description": mapping.description,
            "amount": mapping.amount,
            "debit": mapping.debit,
            "credit": mapping.credit,
            "category": mapping.category,
        }
        for field_name, column in selected.items():
            if column and column not in columns:
                raise Unprocessable(
                    f"Column `{column}` was not found in the file.",
                    details=[
                        {
                            "field": field_name,
                            "code": "unknown_column",
                            "message": "Choose one of the detected columns.",
                        }
                    ],
                )
        if not mapping.date:
            raise Unprocessable(
                "A date column is required.",
                details=[{"field": "date", "code": "required", "message": "Map a date column."}],
            )
        if not mapping.description:
            raise Unprocessable(
                "A description column is required.",
                details=[
                    {
                        "field": "description",
                        "code": "required",
                        "message": "Map a description column.",
                    }
                ],
            )
        has_amount = bool(mapping.amount)
        has_debit_credit = bool(mapping.debit and mapping.credit)
        if bool(mapping.debit) != bool(mapping.credit):
            raise Unprocessable(
                "Map both a debit and a credit column, or a single amount column.",
                details=[
                    {
                        "field": "debit",
                        "code": "incomplete_pair",
                        "message": "Debit and credit must be mapped together.",
                    }
                ],
            )
        if has_amount == has_debit_credit:
            raise Unprocessable(
                "Choose either an amount column or a debit and credit pair.",
                details=[
                    {
                        "field": "amount",
                        "code": "ambiguous_mapping",
                        "message": "Exactly one amount mapping is allowed.",
                    }
                ],
            )

    async def _resolve_account(self, user: User, account_id: UUID) -> Account:
        account = await self.accounts.get(user.id, account_id)
        if account is None:
            raise NotFound("Account not found.")
        if account.is_archived:
            raise Unprocessable(
                "Archived accounts cannot receive imported transactions.",
                details=[
                    {
                        "field": "account_id",
                        "code": "archived",
                        "message": "Choose an active account.",
                    }
                ],
            )
        return account

    async def _resolve_batch(self, user: User, batch_id: UUID) -> ImportBatch:
        batch = await self.imports.get(user.id, batch_id)
        if batch is None:
            raise NotFound("Import batch not found.")
        return batch


__all__ = ["MAX_ROWS", "ImportService"]
