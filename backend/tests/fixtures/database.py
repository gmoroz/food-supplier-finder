"""Фикстуры реальной тестовой PostgreSQL."""

import os
from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import settings
from app.database.session import engine, get_session
from app.main import create_app


@pytest_asyncio.fixture(scope="session")
async def migrated_test_database() -> AsyncIterator[None]:
    """Проверить выбор тестовой БД из make-цели и закрыть engine после прогона."""
    if str(settings.db_url) != os.environ.get("TEST_DB_URL"):
        pytest.fail("Требуется тестовая БД: запускайте make python-api-test или python-api-test-one")
    yield
    await engine.dispose()


@pytest_asyncio.fixture
async def db_session(migrated_test_database: None) -> AsyncIterator[AsyncSession]:
    """Открыть savepoint-сессию с откатом после теста."""
    async with engine.connect() as connection:
        transaction = await connection.begin()
        factory = async_sessionmaker(
            bind=connection,
            expire_on_commit=False,
            join_transaction_mode="create_savepoint",
        )
        async with factory() as session:
            yield session
        if transaction.is_active:
            await transaction.rollback()


@pytest_asyncio.fixture
async def client(db_session: AsyncSession) -> AsyncIterator[AsyncClient]:
    """Создать HTTP-клиент с транзакционной сессией теста."""
    application = create_app()

    async def override_session() -> AsyncIterator[AsyncSession]:
        yield db_session

    application.dependency_overrides[get_session] = override_session
    async with AsyncClient(transport=ASGITransport(app=application), base_url="http://test") as http_client:
        yield http_client
