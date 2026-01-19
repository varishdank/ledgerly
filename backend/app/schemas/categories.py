from __future__ import annotations

from datetime import datetime
from typing import Protocol
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import CategoryKind
from app.schemas.accounts import COLOR_PATTERN


class CategoryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=60)
    kind: CategoryKind
    color: str | None = Field(default=None, pattern=COLOR_PATTERN)
    icon: str | None = Field(default=None, max_length=40)
    sort_order: int = Field(default=0, ge=0, le=32_000)


class CategoryUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str | None = Field(default=None, min_length=1, max_length=60)
    color: str | None = Field(default=None, pattern=COLOR_PATTERN)
    icon: str | None = Field(default=None, max_length=40)
    sort_order: int | None = Field(default=None, ge=0, le=32_000)


class CategoryRecord(Protocol):
    id: UUID
    name: str
    kind: CategoryKind
    color: str | None
    icon: str | None
    is_system: bool
    is_archived: bool
    sort_order: int
    created_at: datetime
    updated_at: datetime


class CategoryRead(BaseModel):
    id: UUID
    name: str
    kind: CategoryKind
    color: str | None
    icon: str | None
    is_system: bool
    is_archived: bool
    sort_order: int
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_category(cls, category: CategoryRecord) -> CategoryRead:
        return cls(
            id=category.id,
            name=category.name,
            kind=category.kind,
            color=category.color,
            icon=category.icon,
            is_system=category.is_system,
            is_archived=category.is_archived,
            sort_order=category.sort_order,
            created_at=category.created_at,
            updated_at=category.updated_at,
        )
