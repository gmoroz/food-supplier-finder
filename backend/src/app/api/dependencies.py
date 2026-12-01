"""Явная проводка зависимостей FastAPI."""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_session

# Ошибка commit должна произойти до отправки ответа.
SessionDep = Annotated[AsyncSession, Depends(get_session, scope="function")]
