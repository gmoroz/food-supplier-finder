"""Явная проводка зависимостей FastAPI."""

from typing import Annotated

from fastapi import Depends, Header, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.repositories.searches import SearchRepository
from app.database.session import get_session
from app.services.access import verify_access_key
from app.services.collection.protocols import SupplierCollector
from app.services.inquiry import InquiryService
from app.services.searches.service import SearchService

# Ошибка commit должна произойти до отправки ответа.
SessionDep = Annotated[AsyncSession, Depends(get_session, scope="function")]


def access_key(x_access_key: Annotated[str | None, Header()] = None) -> str:
    """Проверить заголовок x_access_key и вернуть ключ доступа."""
    return verify_access_key(x_access_key)


def search_service(session: SessionDep) -> SearchService:
    """Создать сервис поиска с репозиторием текущей транзакции."""
    return SearchService(SearchRepository(session))


def supplier_collector(request: Request) -> SupplierCollector:
    """Вернуть сборщик приложения для текущего запроса."""
    collector: SupplierCollector = request.app.state.supplier_collector
    return collector


def inquiry_service(session: SessionDep, request: Request) -> InquiryService:
    """Создать сервис писем с репозиторием и клиентом модели."""
    return InquiryService(SearchRepository(session), request.app.state.inquiry_llm)


access_key_dependency = Depends(access_key)
AccessKeyDep = Annotated[str, access_key_dependency]
CollectorDep = Annotated[SupplierCollector, Depends(supplier_collector)]
SearchServiceDep = Annotated[SearchService, Depends(search_service)]
InquiryServiceDep = Annotated[InquiryService, Depends(inquiry_service)]
