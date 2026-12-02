"""История поисков владельца ключа."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database.models.searches import Search
from app.enums import FailureReason, SearchStatus
from tests.fixtures.searches import configure_search
from tests.integration.test_search_api import Collector


@pytest.fixture
def history_client(client: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> AsyncClient:
    configure_search(client, monkeypatch, Collector())
    monkeypatch.setattr(settings, "access_keys", frozenset({"valid", "other"}))
    return client


async def test_history_new_key_is_empty(history_client: AsyncClient) -> None:
    response = await history_client.get("/api/v1/searches", headers={"X-Access-Key": "valid"})
    assert response.status_code == 200
    assert response.json() == []


async def test_history_new_and_running_search_is_recorded(history_client: AsyncClient) -> None:
    headers = {"X-Access-Key": "valid"}
    payload = {"category": "Молоко", "region": "Москва"}
    first = await history_client.post("/api/v1/searches", headers=headers, json=payload)
    second = await history_client.post("/api/v1/searches", headers=headers, json=payload)
    history = (await history_client.get("/api/v1/searches", headers=headers)).json()
    assert first.status_code == 200
    assert second.json()["id"] == first.json()["id"]
    assert len(history) == 1
    assert history[0]["id"] == first.json()["id"]
    assert history[0]["status"] == "running"
    assert history[0]["failure_reason"] is None


async def test_history_new_search_for_same_query_replaces_previous(
    history_client: AsyncClient, db_session: AsyncSession
) -> None:
    now = datetime.now(UTC) - timedelta(hours=25)
    search = Search(
        id=uuid4(),
        category="Молоко",
        region="Москва",
        normalized_category="молоко",
        normalized_region="москва",
        status=SearchStatus.DONE,
        created_at=now,
        updated_at=now,
    )
    db_session.add(search)
    await db_session.flush()
    headers = {"X-Access-Key": "valid"}
    payload = {"category": "Молоко", "region": "Москва"}
    search.created_at = datetime.now(UTC)
    await db_session.flush()
    first = await history_client.post("/api/v1/searches", headers=headers, json=payload)
    search.created_at = now
    await db_session.flush()
    second = await history_client.post("/api/v1/searches", headers=headers, json=payload)
    history = (await history_client.get("/api/v1/searches", headers=headers)).json()
    assert first.json()["id"] == str(search.id)
    assert second.json()["id"] != first.json()["id"]
    assert [entry["id"] for entry in history] == [second.json()["id"]]


async def test_history_cached_requests_order_and_key_isolation(
    history_client: AsyncClient, db_session: AsyncSession
) -> None:
    now = datetime.now(UTC)
    for category in ("Молоко", "Рыба"):
        db_session.add(
            Search(
                id=uuid4(),
                category=category,
                region="Москва",
                normalized_category=category.casefold(),
                normalized_region="москва",
                status=SearchStatus.DONE,
                created_at=now,
                updated_at=now,
                suppliers_found=3,
            )
        )
    await db_session.flush()
    headers = {"X-Access-Key": "valid"}
    first = await history_client.post(
        "/api/v1/searches", headers=headers, json={"category": "Молоко", "region": "Москва"}
    )
    second = await history_client.post(
        "/api/v1/searches", headers=headers, json={"category": "Рыба", "region": "Москва"}
    )
    before = (await history_client.get("/api/v1/searches", headers=headers)).json()
    assert [entry["id"] for entry in before] == [second.json()["id"], first.json()["id"]]
    repeat = await history_client.post(
        "/api/v1/searches", headers=headers, json={"category": " МОЛОКО ", "region": "Москва"}
    )
    history = (await history_client.get("/api/v1/searches", headers=headers)).json()
    assert repeat.json()["id"] == first.json()["id"]
    assert [entry["id"] for entry in history] == [first.json()["id"], second.json()["id"]]
    assert history[0]["suppliers_found"] == 3
    assert history[0]["requested_at"] > before[1]["requested_at"]
    assert (await history_client.get("/api/v1/searches", headers={"X-Access-Key": "other"})).json() == []


async def test_history_rejected_refresh_is_not_recorded(history_client: AsyncClient, db_session: AsyncSession) -> None:
    now = datetime.now(UTC)
    db_session.add(
        Search(
            id=uuid4(),
            category="Молоко",
            region="Москва",
            normalized_category="молоко",
            normalized_region="москва",
            status=SearchStatus.DONE,
            created_at=now,
            updated_at=now,
        )
    )
    await db_session.flush()
    headers = {"X-Access-Key": "valid"}
    response = await history_client.post(
        "/api/v1/searches", headers=headers, json={"category": "Молоко", "region": "Москва", "refresh": True}
    )
    assert response.status_code == 429
    assert (await history_client.get("/api/v1/searches", headers=headers)).json() == []


async def test_history_includes_failure_reason(history_client: AsyncClient, db_session: AsyncSession) -> None:
    headers = {"X-Access-Key": "valid"}
    response = await history_client.post(
        "/api/v1/searches", headers=headers, json={"category": "Молоко", "region": "Москва"}
    )
    search = await db_session.get(Search, response.json()["id"])
    assert search is not None
    search.status = SearchStatus.FAILED
    search.failure_reason = FailureReason.NO_CANDIDATES
    await db_session.flush()
    history = (await history_client.get("/api/v1/searches", headers=headers)).json()
    assert history[0]["failure_reason"] == "no_candidates"


async def test_history_more_than_eight_requests_returns_latest_eight(
    history_client: AsyncClient, db_session: AsyncSession
) -> None:
    now = datetime.now(UTC) - timedelta(minutes=1)
    headers = {"X-Access-Key": "valid"}
    searches = []
    for index in range(9):
        category = f"Категория {index}"
        search = Search(
            id=uuid4(),
            category=category,
            region="Москва",
            normalized_category=category.casefold(),
            normalized_region="москва",
            status=SearchStatus.DONE,
            created_at=now,
            updated_at=now,
        )
        db_session.add(search)
        searches.append(search)
    await db_session.flush()
    for search in searches:
        response = await history_client.post(
            "/api/v1/searches", headers=headers, json={"category": search.category, "region": "Москва"}
        )
        assert response.status_code == 200
    history = (await history_client.get("/api/v1/searches", headers=headers)).json()
    assert [entry["id"] for entry in history] == [str(search.id) for search in reversed(searches[1:])]
