from __future__ import annotations

from datetime import datetime
from typing import Protocol
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.accounts import COLOR_PATTERN


class TagCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=30)
    color: str | None = Field(default=None, pattern=COLOR_PATTERN)


class TagRecord(Protocol):
    id: UUID
    name: str
    color: str | None
    created_at: datetime


class TagRead(BaseModel):
    id: UUID
    name: str
    color: str | None
    created_at: datetime

    @classmethod
    def from_tag(cls, tag: TagRecord) -> TagRead:
        return cls(id=tag.id, name=tag.name, color=tag.color, created_at=tag.created_at)
