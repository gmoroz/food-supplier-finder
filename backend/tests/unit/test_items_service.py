"""Unit-тесты ItemService на моках репозитория."""

from datetime import UTC, datetime
from unittest.mock import AsyncMock, create_autospec

import pytest
from sqlalchemy.exc import IntegrityError

from app.database.models.items import Item
from app.database.repositories.items import ItemRepository
from app.schemas.items import ItemCreate, ItemPatch, ItemRead
from app.services.exceptions import NotFoundError
from app.services.items import ItemService


def _read(*, item_id: int = 1, title: str = "t") -> ItemRead:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    return ItemRead(id=item_id, title=title, description="", created_at=now, updated_at=now)


@pytest.fixture
def repository() -> AsyncMock:
    return create_autospec(ItemRepository, instance=True)  # type: ignore[no-any-return]


@pytest.fixture
def service(repository: AsyncMock) -> ItemService:
    return ItemService(repository)


async def test_get_raises_when_missing(service: ItemService, repository: AsyncMock) -> None:
    """get поднимает NotFoundError, если записи нет."""
    repository.get_by_id.return_value = None

    with pytest.raises(NotFoundError):
        await service.get(1)


async def test_get_returns_read_schema(service: ItemService, repository: AsyncMock) -> None:
    """get возвращает Read-схему существующей записи."""
    entity = Item(**_read().model_dump())
    repository.get_by_id.return_value = entity

    result = await service.get(1)

    assert result.id == 1
    assert result == _read()


async def test_create_returns_read_schema(service: ItemService, repository: AsyncMock) -> None:
    """create возвращает Pydantic-схему созданной записи."""
    entity = Item(**_read(item_id=2, title="n").model_dump())
    repository.create.return_value = entity
    payload = ItemCreate(title="n", description="d")

    result = await service.create(payload)

    assert result.title == "n"
    repository.create.assert_awaited_once_with(payload)


async def test_update_raises_when_missing(service: ItemService, repository: AsyncMock) -> None:
    """update поднимает NotFoundError при отсутствии записи."""
    repository.get_for_update.return_value = None

    with pytest.raises(NotFoundError):
        await service.update(9, ItemPatch(title="x"))


async def test_delete_raises_when_missing(service: ItemService, repository: AsyncMock) -> None:
    """delete поднимает NotFoundError при отсутствии записи."""
    repository.get_for_update.return_value = None

    with pytest.raises(NotFoundError):
        await service.delete(9)


async def test_list_items_returns_total(service: ItemService, repository: AsyncMock) -> None:
    """list_items отдаёт items и total."""
    entity = Item(**_read().model_dump())
    repository.get_all_by.return_value = [entity]
    repository.get_total_count.return_value = 1

    result = await service.list_items(limit=20, offset=0)

    assert result.total == 1
    assert len(result.items) == 1


@pytest.mark.parametrize("operation", ["create", "update"])
async def test_integrity_error_is_not_reclassified_globally(
    service: ItemService, repository: AsyncMock, operation: str
) -> None:
    failure = IntegrityError("statement", {}, ValueError("unclassified constraint"))
    repository.create.side_effect = failure
    repository.update.side_effect = failure

    with pytest.raises(IntegrityError) as raised:
        if operation == "create":
            await service.create(ItemCreate(title="example"))
        else:
            await service.update(1, ItemPatch(title="example"))

    assert raised.value is failure
