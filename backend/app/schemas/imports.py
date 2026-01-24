from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.models.enums import CategoryKind, ImportRowStatus, ImportStatus
from app.schemas.transactions import AccountRef

DateFormat = Literal[
    "MM/DD/YYYY",
    "DD/MM/YYYY",
    "YYYY-MM-DD",
    "MM/DD/YY",
    "YYYY/MM/DD",
    "DD.MM.YYYY",
]
SignConvention = Literal["signed", "debit_credit", "negative_is_expense"]
DecimalSeparator = Literal[".", ","]


class DetectedFileRead(BaseModel):
    encoding: str
    delimiter: str
    has_header: bool
    columns: list[str]


class MappingInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    date: str | None = None
    description: str | None = None
    amount: str | None = None
    debit: str | None = None
    credit: str | None = None
    category: str | None = None
    date_format: DateFormat = "MM/DD/YYYY"
    decimal_separator: DecimalSeparator = "."
    sign_convention: SignConvention = "signed"
    default_category_id: UUID | None = None


class SuggestedMapping(BaseModel):
    date: str | None = None
    description: str | None = None
    amount: str | None = None
    debit: str | None = None
    credit: str | None = None
    category: str | None = None
    date_format: DateFormat = "MM/DD/YYYY"
    decimal_separator: DecimalSeparator = "."
    sign_convention: SignConvention = "signed"


class ImportRowPreview(BaseModel):
    row_number: int
    status: ImportRowStatus
    date: date | None
    description: str | None
    amount_minor: int | None
    kind: CategoryKind | None
    category_name: str | None
    duplicate: bool
    errors: list[dict[str, str]]


class ImportRowDetail(ImportRowPreview):
    raw: dict[str, Any]
    normalized: dict[str, Any] | None


class ImportRowsMeta(BaseModel):
    page: int
    page_size: int
    total: int
    total_pages: int


class ImportBatchRead(BaseModel):
    id: UUID
    status: ImportStatus
    account: AccountRef
    filename: str
    file_sha256: str
    detected: DetectedFileRead
    suggested_mapping: SuggestedMapping | None
    mapping: dict[str, Any] | None
    row_count: int
    valid_count: int
    invalid_count: int
    duplicate_count: int
    imported_count: int
    error_count: int
    preview: list[ImportRowPreview]
    warnings: list[str]
    created_at: datetime
    committed_at: datetime | None
    undone_at: datetime | None


class ImportBatchSummary(BaseModel):
    id: UUID
    status: ImportStatus
    account: AccountRef
    filename: str
    row_count: int
    imported_count: int
    duplicate_count: int
    error_count: int
    created_at: datetime
    committed_at: datetime | None
    undone_at: datetime | None


class ImportDetailResponse(ImportBatchRead):
    rows: list[ImportRowDetail]
    rows_meta: ImportRowsMeta


class ImportCommitResponse(BaseModel):
    id: UUID
    status: ImportStatus
    row_count: int
    imported_count: int
    duplicate_count: int
    error_count: int
    committed_at: datetime | None
    undone_at: datetime | None


class ImportUndoResponse(BaseModel):
    id: UUID
    status: ImportStatus
    undone_count: int
    undone_at: datetime | None


__all__ = [
    "DetectedFileRead",
    "ImportBatchRead",
    "ImportBatchSummary",
    "ImportCommitResponse",
    "ImportDetailResponse",
    "ImportRowDetail",
    "ImportRowPreview",
    "ImportRowsMeta",
    "ImportUndoResponse",
    "MappingInput",
    "SuggestedMapping",
]
