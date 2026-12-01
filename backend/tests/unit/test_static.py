"""Unit-тесты раздачи статики и SPA-фоллбека."""

from collections.abc import AsyncIterator
from pathlib import Path

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient, Response

from app.config import settings
from app.main import create_app


@pytest.fixture
def static_project(tmp_path: Path) -> Path:
    """Каталог статики с index.html и asset-файлом; секрет лежит снаружи."""
    static_dir = tmp_path / "dist"
    static_dir.mkdir()
    (static_dir / "index.html").write_text("<html>spa</html>", encoding="utf-8")
    (static_dir / "app.js").write_text("console.log(1)", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("SECRET", encoding="utf-8")
    return static_dir


@pytest_asyncio.fixture
async def static_client(static_project: Path) -> AsyncIterator[AsyncClient]:
    """Клиент против приложения со статикой из tmp_path и сессией-заглушкой."""
    settings.static_dir = static_project
    application = create_app()
    try:
        async with AsyncClient(transport=ASGITransport(app=application), base_url="http://test") as client:
            yield client
    finally:
        settings.static_dir = None


@pytest_asyncio.fixture
async def bare_client() -> AsyncIterator[AsyncClient]:
    """Клиент против приложения без статики."""
    settings.static_dir = None
    async with AsyncClient(transport=ASGITransport(app=create_app()), base_url="http://test") as client:
        yield client


async def test_static_serves_asset(static_client: AsyncClient) -> None:
    """Существующий файл статики отдаётся."""
    response = await static_client.get("/app.js")
    assert response.status_code == 200
    assert response.text == "console.log(1)"


async def test_static_falls_back_to_index(static_client: AsyncClient) -> None:
    """Неизвестный GET вне /api/ и /health отдаёт index.html."""
    response = await static_client.get("/some/route")
    assert response.status_code == 200
    assert "spa" in response.text


async def test_api_works_with_static(static_client: AsyncClient) -> None:
    """API отвечает JSON при включённой статике."""
    response = await static_client.get("/health")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")


async def test_api_missing_route_returns_json_404(static_client: AsyncClient) -> None:
    """Несуществующий /api/... отвечает 404 в формате ошибки."""
    response = await static_client.get("/api/v1/nope")
    assert response.status_code == 404
    assert response.json()["error_code"] == "not_found"


async def test_without_static_dir_root_returns_404(bare_client: AsyncClient) -> None:
    """Без STATIC_DIR корень не раздаётся."""
    response = await bare_client.get("/")
    assert response.status_code == 404
    assert response.json()["error_code"] == "not_found"


async def test_without_static_dir_api_route_returns_404_json(bare_client: AsyncClient) -> None:
    """Без STATIC_DIR несуществующий /api/... отвечает 404 с enum-кодом ошибки."""
    response = await bare_client.get("/api/v1/nope")
    assert response.status_code == 404
    assert response.json()["error_code"] == "not_found"


async def test_static_post_unknown_route_not_index(static_client: AsyncClient) -> None:
    """Не-GET запрос вне /api не получает index.html."""
    response = await static_client.post("/some/route")
    _assert_json_not_found(response)


def _assert_json_not_found(response: Response) -> None:
    """Проверить JSON-404 с нейтральным message."""
    assert response.status_code == 404
    assert response.json() == {"error_code": "not_found", "message": "Route not found"}


@pytest.mark.parametrize("path", ["/api", "/api/", "/api/v1/nope"])
async def test_api_unknown_is_json_404_with_and_without_static(
    static_client: AsyncClient,
    bare_client: AsyncClient,
    path: str,
) -> None:
    """/api, /api/ и неизвестный /api/... — JSON-404 и со статикой, и без."""
    for client in (static_client, bare_client):
        _assert_json_not_found(await client.get(path))


@pytest.mark.parametrize(
    ("method", "path", "header_name"),
    [
        ("GET", "/health/", "location"),
        ("PUT", "/health", "allow"),
    ],
)
async def test_static_keeps_route_status_and_header(
    static_client: AsyncClient,
    bare_client: AsyncClient,
    method: str,
    path: str,
    header_name: str,
) -> None:
    """STATIC_DIR не меняет слэш-редирект и 405 с Allow."""
    with_static = await static_client.request(method, path)
    without_static = await bare_client.request(method, path)
    assert with_static.status_code == without_static.status_code
    assert with_static.headers.get(header_name) == without_static.headers.get(header_name)
    assert with_static.status_code != 200


async def test_health_same_with_and_without_static(static_client: AsyncClient, bare_client: AsyncClient) -> None:
    """GET /health со статикой совпадает с ответом без неё."""
    with_static = await static_client.get("/health")
    without_static = await bare_client.get("/health")
    assert with_static.status_code == without_static.status_code == 200
    assert with_static.json() == without_static.json() == {"status": "ok"}


async def test_missing_asset_is_404_not_index(static_client: AsyncClient) -> None:
    """Отсутствующий файл с точкой в имени не подменяется index.html."""
    _assert_json_not_found(await static_client.get("/assets/app-abc.js"))


async def test_health_subpath_is_not_index(static_client: AsyncClient) -> None:
    """Путь под /health не получает SPA-фоллбек."""
    _assert_json_not_found(await static_client.get("/health/dashboard"))


async def test_head_unknown_route_is_index(static_client: AsyncClient) -> None:
    """HEAD вне /api и /health без точки в сегменте отдаёт index.html."""
    response = await static_client.head("/some/route")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")


async def test_static_root_is_index(static_client: AsyncClient) -> None:
    """Корень со статикой отдаёт index.html."""
    response = await static_client.get("/")
    assert response.status_code == 200
    assert "spa" in response.text


async def test_openapi_json_without_debug_is_404(static_project: Path) -> None:
    """При DEBUG=false отсутствующий /openapi.json не подменяется index.html."""
    previous_debug = settings.debug
    settings.debug = False
    settings.static_dir = static_project
    try:
        application = create_app()
        async with AsyncClient(transport=ASGITransport(app=application), base_url="http://test") as client:
            response = await client.get("/openapi.json")
    finally:
        settings.debug = previous_debug
        settings.static_dir = None
    _assert_json_not_found(response)


@pytest.mark.parametrize("path", ["/%2e%2e/secret.txt", "/assets/%2e%2e/%2e%2e/secret.txt"])
async def test_static_encoded_traversal_is_not_served(static_client: AsyncClient, path: str) -> None:
    """Закодированный путь вне STATIC_DIR не отдаёт файл снаружи."""
    response = await static_client.get(path)
    assert "SECRET" not in response.text
    _assert_json_not_found(response)


def test_create_app_missing_static_dir_does_not_raise(tmp_path: Path) -> None:
    """Сборка приложения и OpenAPI не проверяют, что каталог статики существует."""
    settings.static_dir = tmp_path / "missing"
    try:
        application = create_app()
        assert "/health" in application.openapi()["paths"]
    finally:
        settings.static_dir = None


async def test_lifespan_fails_without_index(tmp_path: Path) -> None:
    """Старт сервера падает, если в STATIC_DIR нет index.html."""
    settings.static_dir = tmp_path
    try:
        application = create_app()
        with pytest.raises(RuntimeError, match=r"index\.html"):
            async with application.router.lifespan_context(application):
                pass
    finally:
        settings.static_dir = None


async def test_lifespan_starts_when_index_present(static_project: Path) -> None:
    """Старт сервера проходит, если index.html есть."""
    settings.static_dir = static_project
    try:
        application = create_app()
        async with application.router.lifespan_context(application):
            pass
    finally:
        settings.static_dir = None


async def test_lifespan_starts_without_static_dir() -> None:
    """Без STATIC_DIR старт сервера не требует index.html."""
    settings.static_dir = None
    application = create_app()
    async with application.router.lifespan_context(application):
        pass


async def test_missing_index_request_returns_404_not_500(tmp_path: Path) -> None:
    """Запрос при STATIC_DIR без index.html не заканчивается 500."""
    settings.static_dir = tmp_path
    try:
        application = create_app()
        async with AsyncClient(transport=ASGITransport(app=application), base_url="http://test") as client:
            response = await client.get("/some/route")
    finally:
        settings.static_dir = None
    _assert_json_not_found(response)
