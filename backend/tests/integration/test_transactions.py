"""HTTP-проверки настоящей транзакционной границы запроса."""

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

pytestmark = pytest.mark.integration


async def test_create_success_is_visible_from_another_connection(
    transaction_client: AsyncClient, transaction_engine: AsyncEngine
) -> None:
    """Успешный HTTP-ответ означает уже завершённый commit."""
    response = await transaction_client.post("/test/commit")

    assert response.status_code == 200
    async with transaction_engine.connect() as connection:
        value = await connection.scalar(text("SELECT value FROM transaction_probe WHERE id = 1"))
    assert value == "committed"


async def test_handler_failure_rolls_back_and_releases_connection(
    failing_transaction_client: AsyncClient, transaction_engine: AsyncEngine
) -> None:
    """Ошибка после INSERT откатывает запись и сразу возвращает соединение."""
    response = await failing_transaction_client.post("/test/rollback")

    assert response.status_code == 500
    assert response.headers["X-Checked-Out"] == "0"
    async with transaction_engine.connect() as connection:
        value = await connection.scalar(text("SELECT value FROM transaction_probe WHERE id = 1"))
        idle_transactions = await connection.scalar(
            text(
                "SELECT count(*) FROM pg_stat_activity "
                "WHERE datname = current_database() AND state = 'idle in transaction'"
            )
        )
    assert value is None
    assert idle_transactions == 0


async def test_commit_failure_returns_internal_error(failing_transaction_client: AsyncClient) -> None:
    """Отложенное ограничение проверяется до отправки успешного ответа."""
    response = await failing_transaction_client.post("/test/commit-failure")

    assert response.status_code == 500
    assert response.json() == {"error_code": "internal_error", "message": "Internal Server Error"}
