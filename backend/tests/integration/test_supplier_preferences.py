"""Проверки шорт-листа, заметок и отображения карточек."""

import asyncio
import hashlib
from datetime import UTC, datetime, timedelta
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.api.dependencies import supplier_collector
from app.config import settings
from app.database.models.searches import Search, SearchCard, SupplierPreference
from app.database.repositories.searches import SearchRepository
from app.enums import SearchStatus
from app.services.searches import service as search_service
from tests.fixtures.suppliers import supplier_card


async def _add_supplier_search(session: AsyncSession, domain: str, score: int, created_at: datetime) -> Search:
    """Создать завершённый поиск с одной карточкой поставщика."""
    search = Search(
        id=uuid4(),
        category="Молоко",
        region="Москва",
        normalized_category="молоко",
        normalized_region="москва",
        status=SearchStatus.DONE,
        created_at=created_at,
        updated_at=created_at,
        finished_at=created_at,
    )
    session.add(search)
    await session.flush()
    session.add(
        SearchCard(
            search_id=search.id,
            domain=domain,
            card=supplier_card(domain, score).model_dump(mode="json"),
            created_at=created_at,
        )
    )
    await session.flush()
    return search


async def test_preferences_are_scoped_to_key_and_use_latest_card(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "access_keys", frozenset({"first", "second"}))
    now = datetime.now(UTC)
    searches = []
    for age in (2, 1):
        created = now - timedelta(hours=age)
        search = Search(
            id=uuid4(),
            category="Молоко",
            region="Москва",
            normalized_category="молоко",
            normalized_region="москва",
            status=SearchStatus.DONE,
            created_at=created,
            updated_at=created,
            finished_at=created,
        )
        db_session.add(search)
        await db_session.flush()
        db_session.add(
            SearchCard(
                search_id=search.id,
                domain="one.example",
                card=supplier_card("one.example", 30 - age).model_dump(mode="json"),
                created_at=created,
            )
        )
        searches.append(search)
    await db_session.flush()
    first = {"X-Access-Key": "first"}
    second = {"X-Access-Key": "second"}
    assert (await client.put("/api/v1/shortlist/one.example", headers=first)).status_code == 204
    assert (await client.put("/api/v1/notes/one.example", headers=first, json={"text": "позвонить"})).status_code == 204
    preference = await db_session.get(SupplierPreference, (hashlib.sha256(b"first").hexdigest(), "one.example"))
    assert preference is not None
    assert preference.note == "позвонить"
    for search in searches:
        body = (await client.get(f"/api/v1/searches/{search.id}", headers=first)).json()
        assert body["suppliers"][0]["in_shortlist"] is True
        assert body["suppliers"][0]["note"] == "позвонить"
        assert body["can_refresh"] is True
        other = (await client.get(f"/api/v1/searches/{search.id}", headers=second)).json()
        assert other["suppliers"][0]["in_shortlist"] is False
        assert other["suppliers"][0]["note"] is None
    shortlist = (await client.get("/api/v1/shortlist", headers=first)).json()
    assert len(shortlist) == 1
    assert shortlist[0]["score"]["total"] == 29
    assert (await client.get("/api/v1/shortlist", headers=second)).json() == []
    assert (await client.put("/api/v1/notes/one.example", headers=first, json={"text": ""})).status_code == 204
    assert (await client.delete("/api/v1/shortlist/one.example", headers=first)).status_code == 204
    assert (await client.get("/api/v1/shortlist", headers=first)).json() == []
    assert (await client.get(f"/api/v1/searches/{searches[0].id}", headers=first)).json()["suppliers"][0][
        "note"
    ] is None


async def test_unknown_domain_rejects_writes(client: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "access_keys", frozenset({"first"}))
    headers = {"X-Access-Key": "first"}
    assert (await client.put("/api/v1/shortlist/unknown.example", headers=headers)).status_code == 404
    assert (
        await client.put("/api/v1/notes/unknown.example", headers=headers, json={"text": "текст"})
    ).status_code == 404
    assert (await client.delete("/api/v1/shortlist/unknown.example", headers=headers)).status_code == 204


async def test_search_suppliers_are_sorted_by_score(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "access_keys", frozenset({"first"}))
    now = datetime.now(UTC)
    search = Search(
        id=uuid4(),
        category="Молоко",
        region="Москва",
        normalized_category="молоко",
        normalized_region="москва",
        status=SearchStatus.DONE,
        created_at=now,
        updated_at=now,
        finished_at=now,
    )
    db_session.add(search)
    await db_session.flush()
    for domain, score in (("low.example", 10), ("high.example", 30)):
        db_session.add(
            SearchCard(
                search_id=search.id,
                domain=domain,
                card=supplier_card(domain, score).model_dump(mode="json"),
                created_at=now,
            )
        )
    await db_session.flush()
    response = await client.get(f"/api/v1/searches/{search.id}", headers={"X-Access-Key": "first"})
    assert [card["domain"] for card in response.json()["suppliers"]] == ["high.example", "low.example"]


async def test_stalled_search_is_saved_with_previous_done(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "access_keys", frozenset({"first"}))
    now = datetime.now(UTC)
    previous = Search(
        id=uuid4(),
        category="Молоко",
        region="Москва",
        normalized_category="молоко",
        normalized_region="москва",
        status=SearchStatus.DONE,
        created_at=now - timedelta(hours=2),
        updated_at=now - timedelta(hours=2),
        finished_at=now - timedelta(hours=2),
    )
    stalled = Search(
        id=uuid4(),
        category="Молоко",
        region="Москва",
        normalized_category="молоко",
        normalized_region="москва",
        status=SearchStatus.RUNNING,
        created_at=now - timedelta(minutes=6),
        updated_at=now - timedelta(minutes=6),
    )
    db_session.add_all([previous, stalled])
    await db_session.flush()
    monkeypatch.setattr(search_service, "datetime", Mock(now=Mock(return_value=now)))
    response = await client.get(f"/api/v1/searches/{stalled.id}", headers={"X-Access-Key": "first"})
    assert response.status_code == 200
    assert response.json()["failure"]["reason"] == "stalled"
    assert response.json()["previous_search_id"] == str(previous.id)
    await db_session.refresh(stalled)
    assert stalled.status == SearchStatus.FAILED


async def test_concurrent_preference_writes_are_upserted(
    transaction_engine: AsyncEngine,
    transaction_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "access_keys", frozenset({"first"}))
    waiting_preferences = 0
    all_preferences_checked = asyncio.Event()
    preference_lock = asyncio.Lock()

    async def preference_barrier(repository: SearchRepository, key_hash: str, domain: str) -> SupplierPreference | None:
        nonlocal waiting_preferences
        async with preference_lock:
            waiting_preferences += 1
            if waiting_preferences == 9:
                all_preferences_checked.set()
        await all_preferences_checked.wait()
        return None

    monkeypatch.setattr(SearchRepository, "preference", preference_barrier)
    domain = "concurrent-preference.example"
    search_id = uuid4()
    now = datetime.now(UTC)
    factory = async_sessionmaker(transaction_engine, expire_on_commit=False)
    async with factory.begin() as session:
        session.add(
            Search(
                id=search_id,
                category="Молоко",
                region="Москва",
                normalized_category="молоко",
                normalized_region="москва",
                status=SearchStatus.DONE,
                created_at=now,
                updated_at=now,
                finished_at=now,
            )
        )
        session.add(
            SearchCard(
                search_id=search_id,
                domain=domain,
                card=supplier_card(domain, 30).model_dump(mode="json"),
                created_at=now,
            )
        )
    headers = {"X-Access-Key": "first"}
    responses = await asyncio.gather(
        *(transaction_client.put(f"/api/v1/shortlist/{domain}", headers=headers) for _ in range(8)),
        transaction_client.put(f"/api/v1/notes/{domain}", headers=headers, json={"text": "позвонить"}),
    )
    assert [response.status_code for response in responses] == [204] * 9
    async with factory() as session:
        preference = await session.get(
            SupplierPreference,
            (hashlib.sha256(b"first").hexdigest(), domain),
        )
        assert preference is not None
        assert preference.in_shortlist is True
        assert preference.note == "позвонить"
        await session.delete(preference)
        search = await session.get(Search, search_id)
        assert search is not None
        await session.delete(search)
        await session.commit()


async def test_search_rejects_nul_category(client: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "access_keys", frozenset({"first"}))
    transport = client._transport
    assert isinstance(transport, ASGITransport)
    application = transport.app
    assert isinstance(application, FastAPI)
    application.dependency_overrides[supplier_collector] = lambda: None
    response = await client.post(
        "/api/v1/searches",
        headers={"X-Access-Key": "first"},
        json={"category": "мя\u0000со", "region": "Екатеринбург"},
    )
    assert response.status_code == 422
    assert response.json()["error_code"] == "validation_error"


async def test_note_rejects_nul_text(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "access_keys", frozenset({"first"}))
    await _add_supplier_search(db_session, "prod66.ru", 30, datetime.now(UTC))
    response = await client.put(
        "/api/v1/notes/prod66.ru",
        headers={"X-Access-Key": "first"},
        json={"text": "a\u0000b"},
    )
    assert response.status_code == 422
    assert response.json()["error_code"] == "validation_error"


async def test_path_domain_rejects_nul(client: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "access_keys", frozenset({"first"}))
    response = await client.put(
        "/api/v1/shortlist/a%00b",
        headers={"X-Access-Key": "first"},
    )
    assert response.status_code == 422
    assert response.json()["error_code"] == "validation_error"
