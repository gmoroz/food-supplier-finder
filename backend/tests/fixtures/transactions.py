"""Клиент с отдельной настоящей транзакцией на каждый HTTP-запрос."""

from collections.abc import AsyncIterator

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine
from sqlalchemy.pool import QueuePool
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.api.dependencies import SessionDep
from app.api.error_handlers import unhandled_error_handler
from app.database.session import engine
from app.main import create_app


@pytest_asyncio.fixture
async def transaction_engine(migrated_test_database: None) -> AsyncIterator[AsyncEngine]:
    """Вернуть настоящий engine приложения с очисткой записей до и после теста."""
    async with engine.begin() as connection:
        await connection.execute(text("CREATE TABLE transaction_probe (id integer PRIMARY KEY, value text NOT NULL)"))
    try:
        yield engine
    finally:
        async with engine.begin() as connection:
            await connection.execute(text("DROP TABLE transaction_probe"))


@pytest_asyncio.fixture
async def transaction_client(transaction_engine: AsyncEngine) -> AsyncIterator[AsyncClient]:
    """Создать клиент для конкурентных запросов с настоящей транзакцией на запрос."""
    application = create_app()

    @application.post("/test/commit")
    async def commit(session: SessionDep) -> dict[str, str]:
        await session.execute(text("INSERT INTO transaction_probe VALUES (1, 'committed')"))
        return {"status": "committed"}

    transport = ASGITransport(app=application, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as http_client:
        yield http_client


@pytest_asyncio.fixture
async def failing_transaction_client(transaction_engine: AsyncEngine) -> AsyncIterator[AsyncClient]:
    """Создать маршруты ошибок с настоящей сессионной зависимостью приложения."""
    application = create_app()

    @application.exception_handler(RuntimeError)
    async def handler_error(request: Request, error: Exception) -> JSONResponse:
        response = await unhandled_error_handler(request, error)
        pool = transaction_engine.sync_engine.pool
        assert isinstance(pool, QueuePool)
        response.headers["X-Checked-Out"] = str(pool.checkedout())
        return response

    @application.post("/test/rollback")
    async def rollback(session: SessionDep) -> None:
        await session.execute(text("INSERT INTO transaction_probe VALUES (1, 'rolled back')"))
        raise RuntimeError("handler failed")

    @application.post("/test/commit-failure")
    async def commit_failure(session: SessionDep) -> dict[str, str]:
        await session.execute(
            text(
                "CREATE TEMP TABLE pending_probe (probe_id integer REFERENCES transaction_probe(id) "
                "DEFERRABLE INITIALLY DEFERRED) ON COMMIT DROP"
            )
        )
        await session.execute(text("INSERT INTO pending_probe (probe_id) VALUES (-1)"))
        return {"status": "not committed"}

    transport = ASGITransport(app=application, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as http_client:
        yield http_client
