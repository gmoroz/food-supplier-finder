"""Проверки правил кэширования и ограничения поиска."""

import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.config import settings
from app.database.models.searches import Search
from app.enums import CandidateOrigin, FailureReason, SearchStatus
from app.schemas.collection import CandidatesFound, CollectionEvent
from app.services.searches.collection import stop_collections
from tests.fixtures.searches import configure_search


class WaitingCollector:
    def __init__(self) -> None:
        self.calls = 0
        self.started = asyncio.Event()
        self.release = asyncio.Event()

    async def collect(self, category: str, region: str) -> AsyncIterator[CollectionEvent]:
        self.calls += 1
        self.started.set()
        yield CandidatesFound(total=1)
        await self.release.wait()


async def _seed(
    session: AsyncSession, status: SearchStatus, age: timedelta, reason: FailureReason | None = None
) -> Search:
    now = datetime.now(UTC)
    search = Search(
        id=uuid4(),
        category="Молоко",
        region="Москва",
        normalized_category="молоко",
        normalized_region="москва",
        status=status,
        failure_reason=reason,
        created_at=now - age,
        updated_at=now - age,
        finished_at=now - age if status != SearchStatus.RUNNING else None,
    )
    session.add(search)
    await session.flush()
    return search


async def test_unknown_region_does_not_create_search(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    collector = WaitingCollector()
    configure_search(client, monkeypatch, collector)
    response = await client.post(
        "/api/v1/searches",
        headers={"X-Access-Key": "valid"},
        json={"category": "молоко", "region": "мдаоуаолдца"},
    )
    assert response.status_code == 422
    assert response.json() == {"error_code": "validation_error", "message": "Выберите город или регион из списка"}
    assert await db_session.scalar(select(func.count()).select_from(Search)) == 0
    assert collector.calls == 0


@pytest.mark.parametrize(
    ("entered", "canonical"),
    [
        ("екатеринбург", "Екатеринбург"),
        (" Екатеринбург ", "Екатеринбург"),
        ("Свердловская область", "Свердловская область"),
    ],
)
async def test_valid_region_is_stored_canonically(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch, entered: str, canonical: str
) -> None:
    collector = WaitingCollector()
    configure_search(client, monkeypatch, collector)
    response = await client.post(
        "/api/v1/searches", headers={"X-Access-Key": "valid"}, json={"category": "молоко", "region": entered}
    )
    assert response.status_code == 200
    search = await db_session.get(Search, response.json()["id"])
    assert search is not None
    assert search.region == canonical


async def test_regions_require_key_and_return_sorted_options(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    configure_search(client, monkeypatch, WaitingCollector())
    unauthorized = await client.get("/api/v1/regions")
    response = await client.get("/api/v1/regions", headers={"X-Access-Key": "valid"})
    assert unauthorized.status_code == 401
    assert response.status_code == 200
    options = response.json()
    assert {"name": "Екатеринбург", "region": "Свердловская область"} in options
    assert {"name": "Казань", "region": "Республика Татарстан"} in options
    assert [option for option in options if option["name"] == "Москва"] == [{"name": "Москва", "region": None}]
    assert options == sorted(
        options, key=lambda option: (option["name"].casefold().replace("ё", "е"), option["region"] or "")
    )


@pytest.mark.parametrize("status", [SearchStatus.RUNNING, SearchStatus.DONE])
async def test_existing_running_or_fresh_done_returns_same_search(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch, status: SearchStatus
) -> None:
    collector = WaitingCollector()
    configure_search(client, monkeypatch, collector)
    search = await _seed(db_session, status, timedelta(minutes=10))
    response = await client.post(
        "/api/v1/searches", headers={"X-Access-Key": "valid"}, json={"category": " МОЛОКО ", "region": " москва "}
    )
    assert response.status_code == 200
    assert response.json()["id"] == str(search.id)
    assert collector.calls == 0


async def test_cached_done_precedes_recent_failure_without_collector(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    collector = WaitingCollector()
    configure_search(client, monkeypatch, collector)
    cached = await _seed(db_session, SearchStatus.DONE, timedelta(minutes=10))
    await _seed(db_session, SearchStatus.FAILED, timedelta(seconds=2), FailureReason.NO_CANDIDATES)
    response = await client.post(
        "/api/v1/searches",
        headers={"X-Access-Key": "valid"},
        json={"category": "молоко", "region": "Москва"},
    )
    assert response.status_code == 200
    assert response.json()["id"] == str(cached.id)
    assert collector.calls == 0


async def test_refresh_recent_done_is_rejected(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    collector = WaitingCollector()
    configure_search(client, monkeypatch, collector)
    await _seed(db_session, SearchStatus.DONE, timedelta(minutes=10))
    response = await client.post(
        "/api/v1/searches",
        headers={"X-Access-Key": "valid"},
        json={"category": "молоко", "region": "Москва", "refresh": True},
    )
    assert response.status_code == 429
    assert response.json() == {
        "error_code": "refresh_too_early",
        "message": "Обновление пока недоступно. Попробуйте позже.",
    }
    assert collector.calls == 0


async def test_recent_failed_retry_has_retry_after(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    collector = WaitingCollector()
    configure_search(client, monkeypatch, collector)
    await _seed(db_session, SearchStatus.FAILED, timedelta(seconds=2), FailureReason.NO_CANDIDATES)
    response = await client.post(
        "/api/v1/searches", headers={"X-Access-Key": "valid"}, json={"category": "молоко", "region": "Москва"}
    )
    assert response.status_code == 429
    assert response.json() == {"error_code": "retry_too_early", "message": "Повтор пока недоступен. Попробуйте позже."}
    assert int(response.headers["Retry-After"]) > 0
    assert collector.calls == 0


@pytest.mark.parametrize("refresh", [False, True])
async def test_incomplete_done_recent_retry_waits(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch, refresh: bool
) -> None:
    collector = WaitingCollector()
    configure_search(client, monkeypatch, collector)
    search = await _seed(db_session, SearchStatus.DONE, timedelta(seconds=2))
    search.unavailable_sources = [CandidateOrigin.YANDEX]
    await db_session.flush()
    current = await client.get(f"/api/v1/searches/{search.id}", headers={"X-Access-Key": "valid"})
    assert current.json()["can_refresh"] is True
    response = await client.post(
        "/api/v1/searches",
        headers={"X-Access-Key": "valid"},
        json={"category": "молоко", "region": "Москва", "refresh": refresh},
    )
    assert response.status_code == 429
    assert response.json()["error_code"] == "retry_too_early"
    assert int(response.headers["Retry-After"]) > 0
    assert collector.calls == 0


@pytest.mark.parametrize("refresh", [False, True])
async def test_incomplete_done_after_pause_creates_search(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch, refresh: bool
) -> None:
    collector = WaitingCollector()
    configure_search(client, monkeypatch, collector)
    search = await _seed(db_session, SearchStatus.DONE, timedelta(minutes=2))
    search.unavailable_sources = [CandidateOrigin.YANDEX]
    await db_session.flush()
    response = await client.post(
        "/api/v1/searches",
        headers={"X-Access-Key": "valid"},
        json={"category": "молоко", "region": "Москва", "refresh": refresh},
    )
    assert response.status_code == 200
    assert response.json()["id"] != str(search.id)
    assert response.json()["status"] == "running"


async def test_daily_limit_prevents_collection(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    collector = WaitingCollector()
    configure_search(client, monkeypatch, collector)
    await _seed(db_session, SearchStatus.DONE, timedelta(minutes=2))
    monkeypatch.setattr(settings, "max_searches_per_day", 1)
    response = await client.post(
        "/api/v1/searches", headers={"X-Access-Key": "valid"}, json={"category": "рыба", "region": "Москва"}
    )
    assert response.status_code == 429
    assert response.json() == {
        "error_code": "daily_limit_exceeded",
        "message": "Дневной лимит поисков исчерпан. Попробуйте завтра.",
    }
    assert collector.calls == 0


async def test_running_search_limit_prevents_collection(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    collector = WaitingCollector()
    configure_search(client, monkeypatch, collector)
    for index in range(3):
        search = await _seed(db_session, SearchStatus.RUNNING, timedelta(minutes=1))
        search.normalized_category = f"running-{index}"
        await db_session.flush()
    response = await client.post(
        "/api/v1/searches", headers={"X-Access-Key": "valid"}, json={"category": "рыба", "region": "Москва"}
    )
    assert response.status_code == 429
    assert response.json() == {
        "error_code": "too_many_running_searches",
        "message": "Сейчас идёт слишком много поисков. Попробуйте через пару минут.",
    }
    assert collector.calls == 0


async def test_stalled_search_does_not_count_toward_running_limit(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    collector = WaitingCollector()
    configure_search(client, monkeypatch, collector)
    for index in range(3):
        age = timedelta(minutes=6) if index == 2 else timedelta(minutes=index + 1)
        search = await _seed(db_session, SearchStatus.RUNNING, age)
        search.normalized_category = f"running-{index}"
        await db_session.flush()
    response = await client.post(
        "/api/v1/searches", headers={"X-Access-Key": "valid"}, json={"category": "рыба", "region": "Москва"}
    )
    assert response.status_code == 200
    await collector.started.wait()
    collector.release.set()
    await stop_collections()
    assert collector.calls == 1


async def test_daily_limit_ignores_searches_from_next_utc_day(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    collector = WaitingCollector()
    configure_search(client, monkeypatch, collector)
    search = await _seed(db_session, SearchStatus.DONE, timedelta())
    search.created_at = datetime.now(UTC) + timedelta(days=1)
    await db_session.flush()
    monkeypatch.setattr(settings, "max_searches_per_day", 1)
    response = await client.post(
        "/api/v1/searches",
        headers={"X-Access-Key": "valid"},
        json={"category": "рыба", "region": "Москва"},
    )
    assert response.status_code == 200


async def test_casefold_expands_max_length_category_without_storage_error(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    collector = WaitingCollector()
    configure_search(client, monkeypatch, collector)
    response = await client.post(
        "/api/v1/searches",
        headers={"X-Access-Key": "valid"},
        json={"category": "ß" * 120, "region": "Москва"},
    )
    assert response.status_code == 200


async def test_concurrent_matching_searches_create_one(
    transaction_client: AsyncClient, transaction_engine: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    collector = WaitingCollector()
    configure_search(transaction_client, monkeypatch, collector)
    try:
        responses = await asyncio.gather(
            *(
                transaction_client.post(
                    "/api/v1/searches",
                    headers={"X-Access-Key": "valid"},
                    json={"category": "Молоко", "region": "Москва"},
                )
                for _ in range(2)
            )
        )
        assert [response.status_code for response in responses] == [200, 200]
        assert responses[0].json()["id"] == responses[1].json()["id"]
        await asyncio.wait_for(collector.started.wait(), timeout=10)
        assert collector.calls == 1
    finally:
        await stop_collections()
        async with transaction_engine.begin() as connection:
            await connection.execute(delete(Search))
