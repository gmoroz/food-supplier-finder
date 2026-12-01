import base64
import json

import httpx
import pytest

from app.const.sources import SOURCE_MAX_RESPONSE_BYTES, SOURCE_RETRIES
from app.services.collection.errors import SourceRejectedError, SourceUnavailableError
from app.services.collection.sources.yandex import YandexSource


async def test_yandex_find_sends_four_queries_and_parses_xml() -> None:
    queries: list[str] = []
    xml = b"<yandexsearch><response><results><grouping><group><doc><url>https://supplier.ru/page</url><title>Supplier</title></doc></group></grouping></results></response></yandexsearch>"

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        queries.append(body["query"]["queryText"])
        return httpx.Response(200, json={"rawData": base64.b64encode(xml).decode()})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        source = YandexSource(client, "key", "folder")
        candidate_groups = await source.find("мясо", "Казань")

    assert queries == [
        "мясо оптом производитель Казань",
        "мясо поставщик для ресторанов Казань",
        "купить мясо оптом Казань",
        "мясо оптом с доставкой Казань",
    ]
    assert [len(group) for group in candidate_groups] == [1, 1, 1, 1]
    assert candidate_groups[0][0].domain == "supplier.ru"
    assert candidate_groups[0][0].title == "Supplier"


@pytest.mark.parametrize("key,folder", [("", "folder"), ("key", "")])
async def test_yandex_find_missing_credentials_rejects_without_request(key: str, folder: str) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("unexpected request")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(SourceRejectedError):
            await YandexSource(client, key, folder).find("мясо", "Казань")


@pytest.mark.parametrize("status", [401, 403])
async def test_yandex_find_auth_error_rejects(status: int) -> None:
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda request: httpx.Response(status))) as client:
        with pytest.raises(SourceRejectedError):
            await YandexSource(client, "key", "folder").find("мясо", "Казань")


@pytest.mark.parametrize("status", [429, 500, 503])
async def test_yandex_find_server_errors_exhaust_retries(status: int) -> None:
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda request: httpx.Response(status))) as client:
        with pytest.raises(SourceUnavailableError):
            await YandexSource(client, "key", "folder", retry_delay=0).find("мясо", "Казань")


async def test_yandex_find_timeout_retries_before_unavailable() -> None:
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        raise httpx.ReadTimeout("timeout", request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(SourceUnavailableError):
            await YandexSource(client, "key", "folder", retry_delay=0).find("мясо", "Казань")
    assert attempts == SOURCE_RETRIES


async def test_yandex_find_oversized_response_rejected() -> None:
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, content=b"x" * (SOURCE_MAX_RESPONSE_BYTES + 1))
        )
    ) as client:
        with pytest.raises(SourceUnavailableError):
            await YandexSource(client, "key", "folder").find("мясо", "Казань")
