"""Integration-тесты API items на Postgres."""

from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_session
from app.main import create_app

pytestmark = pytest.mark.integration


async def test_item_crud_roundtrip(client: AsyncClient) -> None:
    """Создание, чтение, изменение и удаление item через HTTP."""
    created = await client.post("/api/v1/items", json={"title": "one", "description": "d"})
    assert created.status_code == 201
    body = created.json()
    item_id = body["id"]
    assert body["title"] == "one"

    listed = await client.get("/api/v1/items")
    assert listed.status_code == 200
    assert listed.json()["total"] >= 1

    fetched = await client.get(f"/api/v1/items/{item_id}")
    assert fetched.status_code == 200
    assert fetched.json()["title"] == "one"

    patched = await client.patch(f"/api/v1/items/{item_id}", json={"title": "two"})
    assert patched.status_code == 200
    assert patched.json()["title"] == "two"

    deleted = await client.delete(f"/api/v1/items/{item_id}")
    assert deleted.status_code == 204

    missing = await client.get(f"/api/v1/items/{item_id}")
    assert missing.status_code == 404
    assert missing.json()["error_code"] == "not_found"


async def test_list_items_paginates_in_id_order_and_keeps_total(client: AsyncClient) -> None:
    created_ids = []
    for index in range(23):
        response = await client.post("/api/v1/items", json={"title": f"page {index}"})
        assert response.status_code == 201
        created_ids.append(response.json()["id"])

    default_page = await client.get("/api/v1/items")
    middle_page = await client.get("/api/v1/items?limit=2&offset=3")
    empty_page = await client.get("/api/v1/items?limit=100&offset=23")

    assert [entry["id"] for entry in default_page.json()["items"]] == created_ids[:20]
    assert [entry["id"] for entry in middle_page.json()["items"]] == created_ids[3:5]
    assert empty_page.json() == {"items": [], "total": 23}
    assert default_page.json()["total"] == middle_page.json()["total"] == 23
    huge_offset_page = await client.get("/api/v1/items?offset=9223372036854775807")
    assert huge_offset_page.status_code == 200
    assert huge_offset_page.json() == {"items": [], "total": 23}


@pytest.mark.parametrize("offset", ["9223372036854775808", "18446744073709551616"])
async def test_list_items_offset_above_int64_returns_validation_error(client: AsyncClient, offset: str) -> None:
    response = await client.get(f"/api/v1/items?offset={offset}")

    assert response.status_code == 422
    assert response.json() == {"error_code": "validation_error", "message": "Request validation failed"}


@pytest.mark.parametrize("item_id", [str(2**63), str(-(2**63) - 1)])
async def test_out_of_int64_id_returns_validation_error(client: AsyncClient, item_id: str) -> None:
    response = await client.get(f"/api/v1/items/{item_id}")

    assert response.status_code == 422
    assert response.json() == {"error_code": "validation_error", "message": "Request validation failed"}


@pytest.mark.parametrize("item_id", [str(2**63 - 1), str(-(2**63))])
async def test_valid_int64_id_without_item_returns_not_found(client: AsyncClient, item_id: str) -> None:
    response = await client.get(f"/api/v1/items/{item_id}")

    assert response.status_code == 404
    assert response.json() == {"error_code": "not_found", "message": "Item not found"}


async def test_health(client: AsyncClient) -> None:
    """Healthcheck отвечает ok."""
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_create_item_with_too_long_title_returns_validation_error(client: AsyncClient) -> None:
    """title длиннее колонки отклоняется как 422, а не падает 500 на INSERT."""
    response = await client.post("/api/v1/items", json={"title": "x" * 201})

    assert response.status_code == 422
    assert response.json()["error_code"] == "validation_error"


async def test_create_item_with_blank_title_returns_validation_error(client: AsyncClient) -> None:
    """title из одних пробелов после strip пуст и отклоняется."""
    response = await client.post("/api/v1/items", json={"title": "   "})

    assert response.status_code == 422
    assert response.json()["error_code"] == "validation_error"


async def test_patch_item_with_null_title_keeps_title(client: AsyncClient) -> None:
    """null в patch-поле означает «не менять», как у node-api и rust-api."""
    created = await client.post("/api/v1/items", json={"title": "keep"})

    patched = await client.patch(f"/api/v1/items/{created.json()['id']}", json={"title": None})

    assert patched.status_code == 200
    assert patched.json()["title"] == "keep"


async def test_commit_failure_does_not_return_success(db_session: AsyncSession) -> None:
    """Ошибка завершения транзакции должна стать ошибкой HTTP, а не успешным ответом."""
    application = create_app()

    async def failing_session() -> AsyncIterator[AsyncSession]:
        yield db_session
        raise RuntimeError("commit failed")

    application.dependency_overrides[get_session] = failing_session
    transport = ASGITransport(app=application, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as http_client:
        response = await http_client.post("/api/v1/items", json={"title": "commit failure"})

    assert response.status_code >= 500
