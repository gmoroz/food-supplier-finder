"""Проверки дневного лимита писем на настоящих транзакциях."""

import asyncio
import json
from contextlib import suppress
from datetime import UTC, datetime
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.config import settings
from app.database.models.searches import Search
from app.enums import SearchStatus
from app.main import create_app
from app.schemas.inquiry import InquiryRead
from app.services.access import hash_access_key
from tests.fixtures.suppliers import supplier_card


class WaitingInquiryLlm:
    def __init__(self) -> None:
        self.calls = 0
        self.release = asyncio.Event()

    async def request(self, *_args: object, **_kwargs: object) -> InquiryRead:
        self.calls += 1
        await self.release.wait()
        return InquiryRead(subject="Запрос КП", body="Здравствуйте")


async def test_concurrent_inquiries_respect_global_daily_limit(
    transaction_engine: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    limit = 2
    request_count = 5
    monkeypatch.setattr(settings, "access_keys", frozenset({"first", "second"}))
    monkeypatch.setattr(settings, "max_inquiries_per_day", limit)
    now = datetime.now(UTC)
    search_id = uuid4()
    search = Search(
        id=search_id,
        status=SearchStatus.DONE,
        created_at=now,
        updated_at=now,
        finished_at=now,
        **dict.fromkeys(("category", "region", "normalized_category", "normalized_region"), "тест"),
    )
    key_hashes = (hash_access_key("first"), hash_access_key("second"))
    async with transaction_engine.begin() as connection:
        await connection.execute(
            text("DELETE FROM inquiry_attempts WHERE key_hash IN (:first, :second)"),
            {"first": key_hashes[0], "second": key_hashes[1]},
        )
        await connection.execute(
            text(
                "INSERT INTO searches (id, category, region, normalized_category, normalized_region, status, "
                "unavailable_sources, created_at, updated_at, finished_at, sites_total, sites_processed, "
                "suppliers_found, not_suppliers, failed_sites) VALUES "
                "(:id, :category, :region, :normalized_category, :normalized_region, :status, '[]', "
                ":created_at, :updated_at, :finished_at, 0, 0, 0, 0, 0)"
            ),
            {
                "id": search_id,
                "category": search.category,
                "region": search.region,
                "normalized_category": search.normalized_category,
                "normalized_region": search.normalized_region,
                "status": search.status,
                "created_at": now,
                "updated_at": now,
                "finished_at": now,
            },
        )
        await connection.execute(
            text(
                "INSERT INTO search_cards (search_id, domain, card, created_at) "
                "VALUES (:id, :domain, CAST(:card AS jsonb), :now)"
            ),
            {
                "id": search_id,
                "domain": "one.example",
                "card": json.dumps(supplier_card("one.example", 20).model_dump(mode="json")),
                "now": now,
            },
        )
    application = create_app()
    llm = WaitingInquiryLlm()
    application.state.inquiry_llm = llm
    transport = httpx.ASGITransport(app=application, raise_app_exceptions=False)
    completed = 0
    completion_changed = asyncio.Event()

    async def send(client: httpx.AsyncClient, key: str) -> httpx.Response:
        nonlocal completed
        response = await client.post("/api/v1/suppliers/one.example/inquiry", headers={"X-Access-Key": key}, json={})
        completed += 1
        completion_changed.set()
        return response

    async def wait_for_rejections() -> None:
        while completed < request_count - limit:
            completion_changed.clear()
            await completion_changed.wait()

    try:
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            requests = [
                asyncio.create_task(send(client, "first" if index % 2 == 0 else "second"))
                for index in range(request_count)
            ]
            with suppress(TimeoutError):
                await asyncio.wait_for(wait_for_rejections(), timeout=2)
            llm.release.set()
            responses = await asyncio.gather(*requests)
        assert llm.calls == limit
        assert sum(response.status_code == 429 for response in responses) == request_count - limit
        assert all(
            response.json()["error_code"] == "inquiry_limit_exceeded"
            for response in responses
            if response.status_code == 429
        )
    finally:
        llm.release.set()
        async with transaction_engine.begin() as connection:
            await connection.execute(
                text("DELETE FROM inquiry_attempts WHERE key_hash IN (:first, :second)"),
                {"first": key_hashes[0], "second": key_hashes[1]},
            )
            await connection.execute(text("DELETE FROM searches WHERE id = :id"), {"id": search_id})
