from __future__ import annotations

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Conflict, NotFound
from app.models.planning import SavedView
from app.models.user import User
from app.repositories.presets import SavedViewRepository
from app.schemas.analytics import PresetCreate, PresetParams, PresetRead


class PresetService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.views = SavedViewRepository(session)

    async def list(self, user: User) -> list[PresetRead]:
        views = await self.views.list_for_user(user.id)
        return [self._read(view) for view in views]

    async def create(self, user: User, payload: PresetCreate) -> PresetRead:
        name = payload.name.strip()
        if await self.views.by_name(user.id, name) is not None:
            raise Conflict(
                "A preset with this name already exists.",
                code="state_conflict",
                details=[
                    {
                        "field": "name",
                        "code": "duplicate",
                        "message": "Choose a different name.",
                    }
                ],
            )
        params = payload.params.model_dump(mode="json", by_alias=True, exclude_none=True)
        view = await self.views.create(user_id=user.id, name=name, params=params)
        await self.session.commit()
        await self.session.refresh(view)
        return self._read(view)

    async def delete(self, user: User, preset_id: UUID) -> None:
        view = await self.views.get(user.id, preset_id)
        if view is None:
            raise NotFound("Preset not found.")
        await self.views.delete(view)
        await self.session.commit()

    @staticmethod
    def _read(view: SavedView) -> PresetRead:
        return PresetRead(
            id=view.id,
            name=view.name,
            params=PresetParams(**view.params),
            created_at=view.created_at,
            updated_at=view.updated_at,
        )


__all__ = ["PresetService"]
