import asyncio
import base64
import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy import delete

from app.config import settings
from app.database.models.searches import Search
from app.database.session import engine
from app.main import create_app
from app.schemas.collection import Candidate
from app.services.collection.errors import SourceRejectedError, SourceUnavailableError
from app.services.collection.sources.productcenter import ProductCenterSource
from app.services.collection.sources.yandex import YandexSource


def llm_response(request: httpx.Request) -> httpx.Response:
    prompt = json.loads(request.content)["messages"][0]["content"]
    supplier = "Поставляем мясо" in prompt
    fields = ("name", "offering", "city", "address", "work_region", "min_order", "price", "delivery", "documents")
    answer: dict[str, dict[str, object]] = {field: {"value": None, "fragments": []} for field in fields}
    answer.update(
        {
            "category_match": {"value": "yes" if supplier else "no", "fragments": [1] if supplier else []},
            "delivery_to_region": {"value": "unknown", "fragments": []},
            "supplier_type": {"value": "unknown", "fragments": []},
        }
    )
    if supplier:
        answer["offering"] = {"value": "мясо оптом", "fragments": [1]}
    return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(answer)}}]})


def fsa_response(request: httpx.Request) -> httpx.Response:
    if request.url.path == "/login":
        expiry = (datetime.now(UTC) + timedelta(hours=8)).timestamp()
        payload = base64.urlsafe_b64encode(json.dumps({"exp": expiry}).encode()).decode().rstrip("=")
        return httpx.Response(200, headers={"authorization": f"Bearer header.{payload}.signature"})
    fixture = json.loads((Path(__file__).parents[1] / "fixtures/fsa-declarations-sample.json").read_text())
    fixture["items"][1]["applicantInn"] = "7707083893"
    return httpx.Response(200, json=fixture)


@pytest_asyncio.fixture
async def pipeline_client(
    migrated_test_database: None, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[tuple[AsyncClient, list[str]]]:
    calls: list[str] = []
    monkeypatch.setattr(settings, "access_keys", frozenset({"valid"}))
    monkeypatch.setattr(settings, "max_searches_per_day", 10)
    monkeypatch.setattr(settings, "yandex_search_api_key", SecretStr("key"))
    monkeypatch.setattr(settings, "llm_api_key", SecretStr("key"))
    monkeypatch.setattr(settings, "llm_model", "model")
    monkeypatch.setattr(settings, "llm_base_url", "https://llm.example/v1")

    def respond(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        host = request.url.host
        if host == "searchapi.api.cloud.yandex.net":
            xml = (
                "<root><group><doc><url>https://supplier.example/</url><title>Поставщик</title></doc></group>"
                "<group><doc><url>https://shop.example/</url><title>Магазин</title></doc></group></root>"
            )
            return httpx.Response(200, json={"rawData": base64.b64encode(xml.encode()).decode()})
        if host == "productcenter.ru":
            pages = {
                "/search/": '<div class="card_item"><a href="/producers/123/a">Ошибка</a></div>',
                "/producers/123/a": '<h1>Ошибка</h1><a id="producer_link">failed.example</a>',
            }
            return httpx.Response(200, text=pages[request.url.path])
        if host == "failed.example":
            return httpx.Response(404)
        if host == "supplier.example":
            return httpx.Response(
                200,
                text="<p>Поставляем мясо оптом. ИНН 7707083893. mail@example.com</p>",
                headers={"content-type": "text/html"},
            )
        if host == "shop.example":
            return httpx.Response(200, text="<p>Розничный магазин.</p>", headers={"content-type": "text/html"})
        if host in {"llm.example", "pub.fsa.gov.ru"}:
            return {"llm.example": llm_response, "pub.fsa.gov.ru": fsa_response}[host](request)
        if host == "egrul.nalog.ru":
            if request.method == "POST":
                return httpx.Response(200, json={"t": "token"})
            return httpx.Response(200, json={"rows": [{"i": "7707083893", "n": "Компания", "r": "01.01.2010"}]})
        raise AssertionError(f"Неожиданный запрос: {request.url}")

    transport = httpx.MockTransport(respond)
    monkeypatch.setattr("app.main.httpx.AsyncClient", lambda: AsyncClient(transport=transport))
    application = create_app()
    async with (
        application.router.lifespan_context(application),
        AsyncClient(transport=ASGITransport(app=application), base_url="http://test") as client,
    ):
        yield client, calls
    async with engine.begin() as connection:
        await connection.execute(delete(Search))


async def _completed_search(client: AsyncClient) -> httpx.Response:
    response = await client.post(
        "/api/v1/searches", headers={"X-Access-Key": "valid"}, json={"category": "мясо", "region": "Москва"}
    )
    assert response.status_code == 200
    search_id = response.json()["id"]
    async with asyncio.timeout(10):
        while True:
            current = await client.get(f"/api/v1/searches/{search_id}", headers={"X-Access-Key": "valid"})
            if current.json()["status"] != "running":
                return current
            await asyncio.sleep(0.01)


async def test_search_pipeline_returns_partial_results(pipeline_client: tuple[AsyncClient, list[str]]) -> None:
    client, calls = pipeline_client
    search = (await _completed_search(client)).json()
    assert search["status"] == "done"
    assert search["unavailable_sources"] == []
    assert search["progress"] == {
        "sites_total": 3,
        "sites_processed": 3,
        "suppliers_found": 1,
        "not_suppliers": 1,
        "failed_sites": 1,
    }
    assert search["suppliers"][0]["offering"]["value"] == "мясо оптом"
    assert search["suppliers"][0]["score"]["total"] > 0
    assert search["suppliers"][0]["legal"]["inn"] == "7707083893"
    assert search["suppliers"][0]["declarations"]["status"] == "found"
    assert search["suppliers"][0]["declarations"]["checked_count"] == 1
    assert search["suppliers"][0]["declarations"]["active_count"] == 1
    assert any("productcenter.ru" in url for url in calls)
    assert any("searchapi.api.cloud.yandex.net" in url for url in calls)


@pytest.mark.parametrize("error_type", [SourceRejectedError, SourceUnavailableError])
async def test_search_reports_unavailable_yandex(
    pipeline_client: tuple[AsyncClient, list[str]], monkeypatch: pytest.MonkeyPatch, error_type: type[Exception]
) -> None:
    async def unavailable(self: YandexSource, category: str, region: str) -> list[list[Candidate]]:
        raise error_type("Yandex unavailable")

    monkeypatch.setattr(YandexSource, "find", unavailable)
    client, _ = pipeline_client
    current = await _completed_search(client)
    assert current.json()["status"] == "done"
    assert current.json()["unavailable_sources"] == ["yandex"]


async def test_search_all_sources_rejected_reports_failed_sources(
    pipeline_client: tuple[AsyncClient, list[str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    async def unavailable(self: object, category: str, region: str) -> list[list[Candidate]]:
        raise SourceRejectedError("unavailable")

    monkeypatch.setattr(YandexSource, "find", unavailable)
    monkeypatch.setattr(ProductCenterSource, "find", unavailable)
    client, _ = pipeline_client
    current = await _completed_search(client)
    assert current.json()["status"] == "failed"
    assert current.json()["unavailable_sources"] == ["yandex", "productcenter"]


async def test_search_denied_and_over_limit_make_no_external_calls(
    pipeline_client: tuple[AsyncClient, list[str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    client, calls = pipeline_client
    denied = await client.post("/api/v1/searches", json={"category": "мясо", "region": "Москва"})
    assert denied.status_code == 401
    assert calls == []
    monkeypatch.setattr(settings, "max_searches_per_day", 0)
    limited = await client.post(
        "/api/v1/searches", headers={"X-Access-Key": "valid"}, json={"category": "мясо", "region": "Москва"}
    )
    assert limited.status_code == 429
    assert calls == []
