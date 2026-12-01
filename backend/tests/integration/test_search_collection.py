"""Проверки фоновых событий и ошибок сборщика."""

import asyncio
from collections.abc import AsyncIterator

import pytest
from httpx import AsyncClient
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncEngine

from app.database.models.searches import Search
from app.enums import SiteOutcome
from app.schemas.collection import CandidatesFound, CollectionEvent, SiteProcessed
from app.services.collection.errors import NoCandidatesError, SourceRejectedError
from app.services.searches.collection import stop_collections
from tests.fixtures.searches import configure_search
from tests.fixtures.suppliers import supplier_card


class SteppedCollector:
    def __init__(self) -> None:
        self.card_saved = asyncio.Event()
        self.finish = asyncio.Event()

    async def collect(self, category: str, region: str) -> AsyncIterator[CollectionEvent]:
        yield CandidatesFound(total=2)
        yield SiteProcessed(domain="one.example", outcome=SiteOutcome.SUPPLIER, card=supplier_card("one.example", 20))
        self.card_saved.set()
        await self.finish.wait()
        yield SiteProcessed(domain="two.example", outcome=SiteOutcome.NOT_SUPPLIER, card=None)


class FailingCollector:
    def __init__(self, error: Exception) -> None:
        self.error = error
        self.finished = asyncio.Event()

    async def collect(self, category: str, region: str) -> AsyncIterator[CollectionEvent]:
        self.finished.set()
        raise self.error
        yield CandidatesFound(total=0)


async def _start(client: AsyncClient) -> str:
    response = await client.post(
        "/api/v1/searches", headers={"X-Access-Key": "valid"}, json={"category": "молоко", "region": "Москва"}
    )
    assert response.status_code == 200
    return str(response.json()["id"])


async def _wait_status(client: AsyncClient, search_id: str, status: str) -> dict[str, object]:
    async with asyncio.timeout(10):
        while True:
            response = await client.get(f"/api/v1/searches/{search_id}", headers={"X-Access-Key": "valid"})
            body: dict[str, object] = response.json()
            if body["status"] == status:
                return body
            await asyncio.sleep(0.01)


async def test_events_persist_progress_before_collection_finishes(
    transaction_client: AsyncClient, transaction_engine: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    collector = SteppedCollector()
    configure_search(transaction_client, monkeypatch, collector)
    try:
        search_id = await _start(transaction_client)
        await asyncio.wait_for(collector.card_saved.wait(), 10)
        response = await transaction_client.get(f"/api/v1/searches/{search_id}", headers={"X-Access-Key": "valid"})
        body = response.json()
        assert body["status"] == "running"
        assert body["progress"] == {
            "sites_total": 2,
            "sites_processed": 1,
            "suppliers_found": 1,
            "not_suppliers": 0,
            "failed_sites": 0,
        }
        assert body["suppliers"][0]["domain"] == "one.example"
        collector.finish.set()
        finished = await _wait_status(transaction_client, search_id, "done")
        assert finished["progress"] == {
            "sites_total": 2,
            "sites_processed": 2,
            "suppliers_found": 1,
            "not_suppliers": 1,
            "failed_sites": 0,
        }
    finally:
        await stop_collections()
        async with transaction_engine.begin() as connection:
            await connection.execute(delete(Search))


@pytest.mark.parametrize(
    ("error", "reason", "retryable"),
    [
        (NoCandidatesError(), "no_candidates", True),
        (SourceRejectedError(), "source_rejected", False),
        (RuntimeError("private detail"), "internal_error", True),
    ],
)
async def test_collection_error_marks_failed(
    transaction_client: AsyncClient,
    transaction_engine: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
    error: Exception,
    reason: str,
    retryable: bool,
) -> None:
    collector = FailingCollector(error)
    configure_search(transaction_client, monkeypatch, collector)
    try:
        search_id = await _start(transaction_client)
        body = await _wait_status(transaction_client, search_id, "failed")
        failure = body["failure"]
        assert isinstance(failure, dict)
        assert failure["reason"] == reason
        assert failure["retryable"] is retryable
        assert (failure["retry_after_seconds"] > 0) is retryable
    finally:
        await stop_collections()
        async with transaction_engine.begin() as connection:
            await connection.execute(delete(Search))
