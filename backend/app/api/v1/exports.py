from __future__ import annotations

from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.errors import Unprocessable
from app.core.time import add_months, current_month
from app.db.session import get_session
from app.models.enums import CategoryKind
from app.models.user import User
from app.repositories.transactions import TransactionFilters
from app.services.exports import ExportService

router = APIRouter(prefix="/exports", tags=["Exports"])


def get_service(session: AsyncSession = Depends(get_session)) -> ExportService:
    return ExportService(session)


@router.get("/transactions.csv")
async def export_transactions(
    user: User = Depends(get_current_user),
    service: ExportService = Depends(get_service),
    date_from: date | None = None,
    date_to: date | None = None,
    account_id: Annotated[list[UUID] | None, Query()] = None,
    category_id: Annotated[list[UUID] | None, Query()] = None,
    tag_id: Annotated[list[UUID] | None, Query()] = None,
    kind: CategoryKind | None = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    min_amount_minor: Annotated[int | None, Query(ge=0)] = None,
    max_amount_minor: Annotated[int | None, Query(ge=0)] = None,
) -> StreamingResponse:
    start = date_from or current_month(user.timezone)
    end = date_to or add_months(start, 1)
    if start >= end:
        raise Unprocessable(
            "The end date must be after the start date.",
            details=[
                {
                    "field": "date_to",
                    "code": "range",
                    "message": "Choose a date after the start date.",
                }
            ],
        )
    filters = TransactionFilters(
        date_from=start,
        date_to=end,
        account_ids=account_id or [],
        category_ids=category_id or [],
        tag_ids=tag_id or [],
        kind=kind,
        query=q.strip() if q and q.strip() else None,
        min_amount_minor=min_amount_minor,
        max_amount_minor=max_amount_minor,
    )
    count = await service.count(user, filters)
    filename = f"ledgerly-transactions-{start.isoformat()}-{end.isoformat()}.csv"
    return StreamingResponse(
        service.stream(user, filters),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Total-Count": str(count),
        },
    )
