"""Проверки HTTP-контракта поисков."""

from collections.abc import AsyncIterator

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.api.dependencies import supplier_collector
from app.config import settings
from app.schemas.collection import CandidatesFound, CollectionEvent
from tests.fixtures.searches import configure_search


class Collector:
    def __init__(self) -> None:
        self.calls = 0

    async def collect(self, category: str, region: str) -> AsyncIterator[CollectionEvent]:
        self.calls += 1
        yield CandidatesFound(total=0)


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/access"),
        ("POST", "/searches"),
        ("GET", "/searches/00000000-0000-0000-0000-000000000001"),
        ("GET", "/shortlist"),
        ("PUT", "/shortlist/example.com"),
        ("DELETE", "/shortlist/example.com"),
        ("PUT", "/notes/example.com"),
        ("GET", "/scoring"),
    ],
)
@pytest.mark.parametrize("key", [None, "wrong"])
async def test_routes_without_valid_key_are_unauthorized(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch, method: str, path: str, key: str | None
) -> None:
    monkeypatch.setattr(settings, "access_keys", frozenset({"valid"}))
    headers = {"X-Access-Key": key} if key else {}
    response = await client.request(method, "/api/v1" + path, headers=headers)
    assert response.status_code == 401
    assert response.json() == {"error_code": "unauthorized", "message": "Ключ доступа не подошёл"}


async def test_search_without_key_does_not_call_collector(client: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    collector = Collector()
    configure_search(client, monkeypatch, collector)
    response = await client.post("/api/v1/searches", json={"category": "молоко", "region": "Москва"})
    assert response.status_code == 401
    assert collector.calls == 0


async def test_search_new_request_returns_running(client: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "access_keys", frozenset({"valid"}))
    collector = Collector()
    transport = client._transport
    assert isinstance(transport, ASGITransport)
    application = transport.app
    assert isinstance(application, FastAPI)
    application.dependency_overrides[supplier_collector] = lambda: collector
    response = await client.post(
        "/api/v1/searches", headers={"X-Access-Key": "valid"}, json={"category": "молоко", "region": "Москва"}
    )
    assert response.status_code == 200
    assert response.json()["status"] == "running"
