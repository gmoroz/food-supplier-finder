"""Асинхронная сессия PostgreSQL и транзакционная граница."""

from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import settings

engine = create_async_engine(settings.async_db_url)
session_factory = async_sessionmaker(engine, expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    """Открыть сессию и завершить транзакцию после обработки запроса."""
    async with session_factory() as session, session.begin():
        yield session
