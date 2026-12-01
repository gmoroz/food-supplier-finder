"""Проверки хранения поисков."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models.searches import Search
from app.enums import SearchStatus


async def test_running_search_duplicate_normalized_key_is_rejected(db_session: AsyncSession) -> None:
    now = datetime.now(UTC)
    for _ in range(2):
        db_session.add(
            Search(
                id=uuid4(),
                category="Молоко",
                region="Москва",
                normalized_category="молоко",
                normalized_region="москва",
                status=SearchStatus.RUNNING,
                created_at=now,
                updated_at=now,
            )
        )

    with pytest.raises(IntegrityError):
        await db_session.flush()
