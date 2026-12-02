import base64
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest

from app.enums import DeclarationStatus
from app.schemas.collection import Declarations
from app.services.collection.registry.declarations import DeclarationsRegistry, search_name


@pytest.mark.parametrize(
    ("legal_name", "expected"),
    [
        ('ОБЩЕСТВО С ОГРАНИЧЕННОЙ ОТВЕТСТВЕННОСТЬЮ "СВИТ ЛАЙФ ФУДСЕРВИС"', "СВИТ ЛАЙФ ФУДСЕРВИС"),
        ('АКЦИОНЕРНОЕ ОБЩЕСТВО "РОМАШКА"', "РОМАШКА"),
        ('ПУБЛИЧНОЕ АКЦИОНЕРНОЕ ОБЩЕСТВО "РОМАШКА"', "РОМАШКА"),
        ("ИНДИВИДУАЛЬНЫЙ ПРЕДПРИНИМАТЕЛЬ ИВАНОВ ИВАН ИВАНОВИЧ", "ИВАНОВ ИВАН ИВАНОВИЧ"),
        ("ООО «РОМАШКА»", "РОМАШКА"),
    ],
)
def test_search_name_legal_forms_are_removed(legal_name: str, expected: str) -> None:
    assert search_name(legal_name) == expected


def token(expiry: datetime) -> str:
    payload = base64.urlsafe_b64encode(json.dumps({"exp": expiry.timestamp()}).encode()).decode().rstrip("=")
    return f"header.{payload}.signature"


async def check_fixture(fixture: dict[str, object]) -> Declarations:
    def respond(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/login":
            expiry = datetime.now(UTC) + timedelta(hours=8)
            return httpx.Response(200, headers={"authorization": "Bearer " + token(expiry)})
        return httpx.Response(200, json=fixture)

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        return await DeclarationsRegistry(client).check("5258068806", "ООО «ТЕСТ»")


async def test_registry_fixture_filters_inn_and_counts_active() -> None:
    fixture = json.loads((Path(__file__).parents[3] / "fixtures/fsa-declarations-sample.json").read_text())
    active = fixture["items"][1]
    fixture["items"] = [
        active,
        {**active, "id": 42, "number": "42"},
        {**active, "id": 43, "number": "43"},
        {**active, "id": 44, "number": "44"},
        {**active, "applicantInn": "other"},
        fixture["items"][0],
    ]

    declarations = await check_fixture(fixture)
    assert declarations.status == DeclarationStatus.FOUND
    assert declarations.checked_count == 5
    assert declarations.active_count == 4
    assert [entry.number for entry in declarations.latest] == [active["number"], "42", "43"]
    assert declarations.latest[0].url == f"https://pub.fsa.gov.ru/rds/declaration/view/{active['id']}"


@pytest.mark.parametrize("expired", [False, True])
async def test_registry_reauthenticates_after_401_or_expiry(expired: bool) -> None:
    logins = 0
    requests = 0

    def respond(request: httpx.Request) -> httpx.Response:
        nonlocal logins, requests
        if request.url.path == "/login":
            logins += 1
            expiry = datetime.now(UTC) + timedelta(seconds=1 if expired and logins == 1 else 3600)
            return httpx.Response(200, headers={"authorization": "Bearer " + token(expiry)})
        requests += 1
        if not expired and requests == 1:
            return httpx.Response(401)
        return httpx.Response(200, json={"items": []})

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        registry = DeclarationsRegistry(client)
        await registry.check("123", "ООО «ТЕСТ»")
        if expired:
            await registry.check("123", "ООО «ТЕСТ»")
    assert logins == 2


async def test_registry_failure_returns_check_failed(caplog: pytest.LogCaptureFixture) -> None:
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda request: httpx.Response(403))) as client:
        declarations = await DeclarationsRegistry(client).check("123", "ООО «ТЕСТ»")
    assert declarations.status == DeclarationStatus.CHECK_FAILED
    assert caplog.text


async def test_registry_inactive_documents_are_found() -> None:
    fixture = json.loads((Path(__file__).parents[3] / "fixtures/fsa-declarations-sample.json").read_text())
    fixture["items"] = [fixture["items"][0]]

    declarations = await check_fixture(fixture)
    assert declarations.status == DeclarationStatus.FOUND
    assert declarations.checked_count == 1
    assert declarations.active_count == 0
    assert declarations.latest == []
