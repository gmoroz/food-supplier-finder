"""Репозиторий Item."""

from sqlalchemy import BigInteger, func, literal, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models.items import Item
from app.schemas.items import ItemCreate, ItemPatch


class ItemRepository:
    """Операции PostgreSQL с items без управления транзакцией."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(self, payload: ItemCreate) -> Item:
        """Добавить item из проверенного payload и вернуть ORM-объект."""
        entity = Item(**payload.model_dump())
        self._session.add(entity)
        await self._session.flush()
        return entity

    async def get_by_id(self, item_id: int) -> Item | None:
        """Найти item по int64 id; вернуть None при отсутствии."""
        statement = select(Item).where(Item.id == literal(item_id, BigInteger))
        return await self._session.scalar(statement)

    async def get_for_update(self, item_id: int) -> Item | None:
        """Найти и заблокировать item по id до конца транзакции."""
        statement = select(Item).where(Item.id == literal(item_id, BigInteger)).with_for_update()
        return await self._session.scalar(statement)

    async def update(self, entity: Item, payload: ItemPatch) -> Item:
        """Применить переданные поля payload и вернуть обновлённый item."""
        for field_name, value in payload.model_dump(exclude_unset=True).items():
            setattr(entity, field_name, value)
        await self._session.flush()
        await self._session.refresh(entity)
        return entity

    async def delete(self, entity: Item) -> None:
        """Удалить item в текущей транзакции."""
        await self._session.delete(entity)
        await self._session.flush()

    async def get_all_by(self, *, limit: int, offset: int) -> list[Item]:
        """Получить страницу items по возрастанию id с limit и offset."""
        statement = select(Item).order_by(Item.id).limit(limit).offset(offset)
        return list((await self._session.scalars(statement)).all())

    async def get_total_count(self) -> int:
        """Вернуть число всех items независимо от страницы."""
        return int(await self._session.scalar(select(func.count()).select_from(Item)) or 0)
