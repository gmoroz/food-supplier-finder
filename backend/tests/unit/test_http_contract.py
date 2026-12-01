"""Контракт HTTP: validation/405/messages/security-заголовки."""

from collections.abc import AsyncIterator
from typing import cast
from unittest.mock import AsyncMock

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient, Response

from app.api.dependencies import get_item_service
from app.config import settings
from app.main import create_app
from app.schemas.common import ListResponse
from app.services.exceptions import NotFoundError
from app.services.items import ItemService

SECURITY_HEADERS = {
    "x-content-type-options": "nosniff",
    "x-frame-options": "DENY",
    "referrer-policy": "no-referrer",
}


@pytest_asyncio.fixture
async def contract_client() -> AsyncIterator[AsyncClient]:
    """Клиент против приложения без статики с подменой сервисного слоя."""
    settings.static_dir = None
    application = create_app()

    service = AsyncMock(spec=ItemService)
    service.get.side_effect = NotFoundError
    service.list_items.return_value = ListResponse(items=[], total=0)

    def override_service() -> ItemService:
        return cast(ItemService, service)

    application.dependency_overrides[get_item_service] = override_service

    async with AsyncClient(transport=ASGITransport(app=application), base_url="http://test") as http:
        yield http


def _assert_security_headers(response: Response) -> None:
    """Проверить security-заголовки на любом ответе приложения."""
    for name, value in SECURITY_HEADERS.items():
        assert response.headers.get(name) == value


async def test_non_json_body_returns_422_validation_error(contract_client: AsyncClient) -> None:
    """Не-JSON при Content-Type application/json -> 422 validation_error."""
    response = await contract_client.post(
        "/api/v1/items",
        content=b"not-json",
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 422
    assert response.json() == {
        "error_code": "validation_error",
        "message": "Request validation failed",
    }
    _assert_security_headers(response)


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("PUT", "/api/v1/items"),
        ("OPTIONS", "/api/v1/items"),
        ("PUT", "/health"),
    ],
)
async def test_unsupported_method_returns_405_error_read(
    contract_client: AsyncClient,
    method: str,
    path: str,
) -> None:
    """Неподдерживаемый метод на существующем пути -> 405 ErrorRead + Allow."""
    response = await contract_client.request(method, path)

    assert response.status_code == 405
    assert response.json() == {
        "error_code": "method_not_allowed",
        "message": "Method not allowed",
    }
    allow = response.headers.get("allow")
    assert allow is not None
    assert allow != ""
    _assert_security_headers(response)


async def test_put_items_allow_lists_get_head_and_post(contract_client: AsyncClient) -> None:
    """Allow для PUT /api/v1/items перечисляет GET, HEAD и POST."""
    response = await contract_client.request("PUT", "/api/v1/items")

    assert response.status_code == 405
    allow_methods = {part.strip().upper() for part in response.headers["allow"].split(",")}
    assert {"GET", "HEAD", "POST"}.issubset(allow_methods)


@pytest.mark.parametrize(
    ("path",),
    [
        ("/health",),
        ("/api/v1/items",),
        ("/api/v1/items/1",),
    ],
)
async def test_head_matches_get_status_without_body(
    contract_client: AsyncClient,
    path: str,
) -> None:
    """HEAD на GET-ресурсе -> тот же статус, что GET, без тела."""
    get_response = await contract_client.get(path)
    head_response = await contract_client.head(path)

    assert head_response.status_code == get_response.status_code
    assert head_response.content == b""
    assert head_response.headers.get("content-type") == get_response.headers.get("content-type")
    assert head_response.headers.get("content-length") == get_response.headers.get("content-length")
    _assert_security_headers(head_response)


async def test_unknown_api_route_returns_english_not_found(contract_client: AsyncClient) -> None:
    """Неизвестный /api/... -> 404 not_found с английским Route not found."""
    response = await contract_client.get("/api/v1/nope")

    assert response.status_code == 404
    assert response.json() == {"error_code": "not_found", "message": "Route not found"}
    _assert_security_headers(response)


async def test_missing_item_returns_english_item_not_found(contract_client: AsyncClient) -> None:
    """Отсутствующий item -> 404 not_found с английским Item not found."""
    response = await contract_client.get("/api/v1/items/999999")

    assert response.status_code == 404
    assert response.json() == {"error_code": "not_found", "message": "Item not found"}
    _assert_security_headers(response)


@pytest.mark.parametrize("item_id", ["word", "1.5", str(2**63), str(-(2**63) - 1)])
async def test_invalid_item_id_returns_validation_error(contract_client: AsyncClient, item_id: str) -> None:
    response = await contract_client.get(f"/api/v1/items/{item_id}")

    assert response.status_code == 422
    assert response.json() == {"error_code": "validation_error", "message": "Request validation failed"}


@pytest.mark.parametrize("query", ["limit=0", "limit=101", "limit=no", "offset=-1", "offset=no"])
async def test_invalid_pagination_returns_validation_error(contract_client: AsyncClient, query: str) -> None:
    response = await contract_client.get(f"/api/v1/items?{query}")

    assert response.status_code == 422
    assert response.json() == {"error_code": "validation_error", "message": "Request validation failed"}


async def test_unhandled_exception_returns_internal_error_with_security_headers() -> None:
    application = create_app()

    @application.get("/test/failure")
    async def failure() -> None:
        raise RuntimeError("private failure detail")

    transport = ASGITransport(app=application, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as http_client:
        response = await http_client.get("/test/failure")

    assert response.status_code == 500
    assert response.json() == {"error_code": "internal_error", "message": "Internal Server Error"}
    _assert_security_headers(response)


async def test_health_includes_security_headers(contract_client: AsyncClient) -> None:
    """GET /health отдаёт security-заголовки."""
    response = await contract_client.get("/health")

    assert response.status_code == 200
    _assert_security_headers(response)
