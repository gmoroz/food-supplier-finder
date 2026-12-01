"""Сервис Item."""

from app.database.repositories.items import ItemRepository
from app.schemas.common import ListResponse
from app.schemas.items import ItemCreate, ItemPatch, ItemRead
from app.services.exceptions import NotFoundError


class ItemService:
    """Сценарии items; наружу возвращаются только Pydantic-схемы."""

    def __init__(self, repository: ItemRepository) -> None:
        self._repository = repository

    async def list_items(self, *, limit: int, offset: int) -> ListResponse[ItemRead]:
        """Вернуть страницу limit/offset и число всех items."""
        total = await self._repository.get_total_count()
        entities = await self._repository.get_all_by(limit=limit, offset=offset) if offset < total else []
        return ListResponse(items=[ItemRead.model_validate(entity) for entity in entities], total=total)

    async def get(self, item_id: int) -> ItemRead:
        """Вернуть item по id или поднять NotFoundError."""
        entity = await self._repository.get_by_id(item_id)
        if entity is None:
            raise NotFoundError
        return ItemRead.model_validate(entity)

    async def create(self, payload: ItemCreate) -> ItemRead:
        """Создать item из payload и вернуть схему чтения."""
        entity = await self._repository.create(payload)
        return ItemRead.model_validate(entity)

    async def update(self, item_id: int, payload: ItemPatch) -> ItemRead:
        """Заблокировать item по id, применить payload и вернуть схему чтения."""
        entity = await self._repository.get_for_update(item_id)
        if entity is None:
            raise NotFoundError
        updated = await self._repository.update(entity, payload)
        return ItemRead.model_validate(updated)

    async def delete(self, item_id: int) -> None:
        """Заблокировать и удалить item по id либо поднять NotFoundError."""
        entity = await self._repository.get_for_update(item_id)
        if entity is None:
            raise NotFoundError
        await self._repository.delete(entity)
