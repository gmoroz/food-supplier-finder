"""Маршруты items."""

from typing import Annotated

from fastapi import APIRouter, Query
from fastapi import status as http_status

from app.api.dependencies import ItemServiceDep
from app.schemas.common import ListResponse
from app.schemas.items import ItemCreate, ItemId, ItemPagination, ItemPatch, ItemRead

router = APIRouter(prefix="/items", tags=["items"])


@router.get("")
async def list_items(service: ItemServiceDep, pagination: Annotated[ItemPagination, Query()]) -> ListResponse[ItemRead]:
    """Получить страницу items по limit/offset вместе с общим числом записей."""
    return await service.list_items(limit=pagination.limit, offset=pagination.offset)


@router.post("", status_code=http_status.HTTP_201_CREATED)
async def create_item(payload: ItemCreate, service: ItemServiceDep) -> ItemRead:
    """Создать item."""
    return await service.create(payload)


@router.get("/{item_id}")
async def get_item(item_id: ItemId, service: ItemServiceDep) -> ItemRead:
    """Получить item."""
    return await service.get(item_id)


@router.patch("/{item_id}")
async def update_item(item_id: ItemId, payload: ItemPatch, service: ItemServiceDep) -> ItemRead:
    """Изменить item."""
    return await service.update(item_id, payload)


@router.delete("/{item_id}", status_code=http_status.HTTP_204_NO_CONTENT)
async def delete_item(item_id: ItemId, service: ItemServiceDep) -> None:
    """Удалить item."""
    await service.delete(item_id)
