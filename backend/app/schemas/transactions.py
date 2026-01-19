from __future__ import annotations

from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import AccountType, CategoryKind
from app.schemas.accounts import MINOR_LIMIT


class TransactionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    account_id: UUID
    category_id: UUID
    amount_minor: int = Field(ge=1, le=MINOR_LIMIT)
    transaction_date: date
    description: str = Field(min_length=1, max_length=200)
    notes: str | None = Field(default=None, max_length=2000)
    tag_ids: list[UUID] = Field(default_factory=list, max_length=10)


class TransactionUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    account_id: UUID | None = None
    category_id: UUID | None = None
    amount_minor: int | None = Field(default=None, ge=1, le=MINOR_LIMIT)
    transaction_date: date | None = None
    description: str | None = Field(default=None, min_length=1, max_length=200)
    notes: str | None = Field(default=None, max_length=2000)
    tag_ids: list[UUID] | None = Field(default=None, max_length=10)


class AccountRef(BaseModel):
    id: UUID
    name: str
    type: AccountType


class CategoryRef(BaseModel):
    id: UUID
    name: str
    color: str | None
    is_archived: bool


class TagRef(BaseModel):
    id: UUID
    name: str
    color: str | None


class TransactionRead(BaseModel):
    id: UUID
    transaction_date: date
    kind: CategoryKind
    amount_minor: int
    description: str
    notes: str | None
    account: AccountRef
    category: CategoryRef
    tags: list[TagRef]
    created_at: datetime
    updated_at: datetime


class TransactionMeta(BaseModel):
    page: int
    page_size: int
    total: int
    total_pages: int


class TransactionTotals(BaseModel):
    count: int
    income_minor: int
    expense_minor: int
    net_minor: int


class TransactionListResponse(BaseModel):
    items: list[TransactionRead]
    meta: TransactionMeta
    totals: TransactionTotals


class TransactionDeleteResponse(BaseModel):
    id: UUID
    deleted_at: datetime
    undo_expires_at: datetime
