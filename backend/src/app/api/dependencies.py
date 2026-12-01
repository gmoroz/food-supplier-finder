"""Явная проводка зависимостей FastAPI."""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.repositories.items import ItemRepository
from app.database.session import get_session
from app.services.items import ItemService

# Ошибка commit должна произойти до отправки ответа.
SessionDep = Annotated[AsyncSession, Depends(get_session, scope="function")]


def get_item_service(session: SessionDep) -> ItemService:
    """Собрать сервис items."""
    return ItemService(ItemRepository(session))


ItemServiceDep = Annotated[ItemService, Depends(get_item_service)]
