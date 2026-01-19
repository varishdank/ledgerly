from __future__ import annotations

from datetime import datetime
from typing import Protocol
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import AccountType

COLOR_PATTERN = r"^#[0-9a-fA-F]{6}$"
MINOR_LIMIT = 1_000_000_000_000_000


class AccountCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=80)
    type: AccountType
    opening_balance_minor: int = Field(default=0, ge=-MINOR_LIMIT, le=MINOR_LIMIT)
    color: str | None = Field(default=None, pattern=COLOR_PATTERN)


class AccountUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str | None = Field(default=None, min_length=1, max_length=80)
    type: AccountType | None = None
    color: str | None = Field(default=None, pattern=COLOR_PATTERN)


class AccountRecord(Protocol):
    id: UUID
    name: str
    type: AccountType
    currency: str
    opening_balance_minor: int
    color: str | None
    is_archived: bool
    created_at: datetime
    updated_at: datetime


class AccountRead(BaseModel):
    id: UUID
    name: str
    type: AccountType
    currency: str
    opening_balance_minor: int
    balance_minor: int
    color: str | None
    is_archived: bool
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_account(cls, account: AccountRecord, *, balance_minor: int) -> AccountRead:
        return cls(
            id=account.id,
            name=account.name,
            type=account.type,
            currency=account.currency,
            opening_balance_minor=account.opening_balance_minor,
            balance_minor=balance_minor,
            color=account.color,
            is_archived=account.is_archived,
            created_at=account.created_at,
            updated_at=account.updated_at,
        )
