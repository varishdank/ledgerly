from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_session
from app.models.user import User
from app.schemas.imports import (
    ImportBatchRead,
    ImportBatchSummary,
    ImportCommitResponse,
    ImportDetailResponse,
    ImportUndoResponse,
    MappingInput,
)
from app.services.imports import ImportService

router = APIRouter(prefix="/imports", tags=["Imports"])


def get_service(session: AsyncSession = Depends(get_session)) -> ImportService:
    return ImportService(session)


@router.post("", response_model=ImportBatchRead, status_code=status.HTTP_201_CREATED)
async def upload_import(
    file: Annotated[UploadFile, File()],
    account_id: Annotated[UUID, Form()],
    user: User = Depends(get_current_user),
    service: ImportService = Depends(get_service),
    encoding: Annotated[str | None, Form()] = None,
    delimiter: Annotated[str | None, Form()] = None,
) -> ImportBatchRead:
    data = await file.read()
    return await service.upload(
        user,
        account_id=account_id,
        filename=file.filename or "import.csv",
        data=data,
        content_type=file.content_type,
        encoding=encoding,
        delimiter=delimiter,
    )


@router.get("", response_model=list[ImportBatchSummary])
async def list_imports(
    user: User = Depends(get_current_user),
    service: ImportService = Depends(get_service),
) -> list[ImportBatchSummary]:
    return await service.list_history(user)


@router.get("/{batch_id}", response_model=ImportDetailResponse)
async def read_import(
    batch_id: UUID,
    rows_page: Annotated[int, Query(ge=1)] = 1,
    rows_page_size: Annotated[int, Query(ge=1, le=200)] = 50,
    user: User = Depends(get_current_user),
    service: ImportService = Depends(get_service),
) -> ImportDetailResponse:
    return await service.detail(user, batch_id, rows_page=rows_page, rows_page_size=rows_page_size)


@router.put("/{batch_id}/mapping", response_model=ImportBatchRead)
async def update_mapping(
    batch_id: UUID,
    payload: MappingInput,
    user: User = Depends(get_current_user),
    service: ImportService = Depends(get_service),
) -> ImportBatchRead:
    return await service.apply_mapping(user, batch_id, payload)


@router.post("/{batch_id}/commit", response_model=ImportCommitResponse)
async def commit_import(
    batch_id: UUID,
    user: User = Depends(get_current_user),
    service: ImportService = Depends(get_service),
) -> ImportCommitResponse:
    return await service.commit(user, batch_id)


@router.post("/{batch_id}/undo", response_model=ImportUndoResponse)
async def undo_import(
    batch_id: UUID,
    user: User = Depends(get_current_user),
    service: ImportService = Depends(get_service),
) -> ImportUndoResponse:
    return await service.undo(user, batch_id)
