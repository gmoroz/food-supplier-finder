from datetime import date

import httpx
import pytest

from app.enums import LegalStatus
from app.services.collection.registry import EgrulRegistry


@pytest.mark.parametrize(
    ("inn", "row", "status", "registered"),
    [
        (
            "7707083893",
            {
                "c": "ПАО СБЕРБАНК",
                "i": "7707083893",
                "k": "ul",
                "n": 'ПУБЛИЧНОЕ АКЦИОНЕРНОЕ ОБЩЕСТВО "СБЕРБАНК РОССИИ"',
                "r": "16.08.2002",
            },
            LegalStatus.ACTIVE,
            date(2002, 8, 16),
        ),
        (
            "5190400331",
            {
                "c": 'АО "МУРМАНСК-ВТИ"',
                "e": "28.05.2021",
                "i": "5190400331",
                "k": "ul",
                "n": 'АКЦИОНЕРНОЕ ОБЩЕСТВО "МУРМАНСК-ВТИ"',
                "r": "27.12.2002",
            },
            LegalStatus.INACTIVE,
            date(2002, 12, 27),
        ),
    ],
)
async def test_registry_live_response_fields(
    inn: str, row: dict[str, str], status: LegalStatus, registered: date
) -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            assert request.content == f"query={inn}".encode()
            return httpx.Response(200, json={"t": "token", "captchaRequired": False})
        return httpx.Response(200, json={"rows": [row]})

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        legal = await EgrulRegistry(client).check(inn)

    assert legal.status == status
    assert legal.legal_name == row["n"]
    assert legal.registered_on == registered


@pytest.mark.parametrize("reply", [{"captchaRequired": True}, {"rows": []}, {"status": "error"}])
async def test_registry_unsuccessful_response_is_check_failed(reply: dict[str, object]) -> None:
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json=reply))
    ) as client:
        legal = await EgrulRegistry(client).check("7707083893")
    assert legal.status == LegalStatus.CHECK_FAILED


async def test_registry_timeout_is_check_failed() -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timeout", request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        legal = await EgrulRegistry(client).check("7707083893")
    assert legal.status == LegalStatus.CHECK_FAILED


async def test_registry_pending_result_keeps_search_token(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []

    async def sleep(seconds: float) -> None:
        pass

    def respond(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        if request.method == "POST":
            return httpx.Response(200, json={"t": "token", "captchaRequired": False})
        if calls.count("/search-result/token") == 1:
            return httpx.Response(200, json={"status": "wait"})
        return httpx.Response(200, json={"rows": [{"i": "7707083893", "n": "ПАО СБЕРБАНК", "r": "16.08.2002"}]})

    monkeypatch.setattr("app.services.collection.registry.asyncio.sleep", sleep)
    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        legal = await EgrulRegistry(client).check("7707083893")
    assert calls == ["/", "/search-result/token", "/search-result/token"]
    assert legal.status == LegalStatus.ACTIVE
