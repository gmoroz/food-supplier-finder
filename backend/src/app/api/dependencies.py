"""Явная проводка зависимостей FastAPI."""

from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, Header, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.repositories.searches import SearchRepository
from app.database.session import get_session
from app.services.access import verify_access_key
from app.services.collection.protocols import SupplierCollector
from app.services.searches.service import SearchService

# Ошибка commit должна произойти до отправки ответа.
SessionDep = Annotated[AsyncSession, Depends(get_session, scope="function")]


def access_key(x_access_key: Annotated[str | None, Header()] = None) -> str:
    """Проверить заголовок x_access_key и вернуть ключ доступа."""
    return verify_access_key(x_access_key)


def search_service(session: SessionDep) -> SearchService:
    """Создать сервис поиска с репозиторием текущей транзакции."""
    return SearchService(SearchRepository(session))


def supplier_collector() -> SupplierCollector:
    """Вернуть сборщик поставщиков после его подключения."""
    raise RuntimeError("сборщик поставщиков не подключён")


def collector_factory(request: Request) -> Callable[[], SupplierCollector]:
    """Вернуть фабрику сборщика с учётом подмен приложения."""
    provider = request.app.dependency_overrides.get(supplier_collector, supplier_collector)

    def resolve() -> SupplierCollector:
        collector: SupplierCollector = provider()
        return collector

    return resolve


access_key_dependency = Depends(access_key)
AccessKeyDep = Annotated[str, access_key_dependency]
CollectorDep = Annotated[Callable[[], SupplierCollector], Depends(collector_factory)]
SearchServiceDep = Annotated[SearchService, Depends(search_service)]
