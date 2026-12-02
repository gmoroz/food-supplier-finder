"""Правила создания, чтения поисков и пользовательских отметок."""

import math
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from app.config import settings
from app.const.searches import (
    CACHE_TTL_HOURS,
    HISTORY_LIMIT,
    MAX_RUNNING_SEARCHES,
    REFRESH_MIN_AGE_MINUTES,
    RETRY_PAUSE_SECONDS,
    STALL_TIMEOUT_MINUTES,
)
from app.database.models.searches import Search, SearchRequest
from app.database.repositories.searches import SearchRepository
from app.enums import ErrorCode, FailureReason, SearchStatus
from app.schemas.searches import (
    SearchCreate,
    SearchFailure,
    SearchHistoryEntry,
    SearchProgress,
    SearchRead,
    SupplierRead,
)
from app.services.access import hash_access_key
from app.services.exceptions import NotFoundError, ServiceError


def _normalize(value: str) -> str:
    return " ".join(value.casefold().split())


def _key_hash(key: str) -> str:
    return hash_access_key(key)


def _retry_seconds(search: Search, now: datetime) -> int:
    if search.finished_at is None:
        return 0
    return max(0, math.ceil((search.finished_at + timedelta(seconds=RETRY_PAUSE_SECONDS) - now).total_seconds()))


class SearchService:
    """Правила поиска и отметок для репозитория repo."""

    def __init__(self, repo: SearchRepository) -> None:
        self.repo = repo

    async def create(self, payload: SearchCreate, key: str) -> tuple[SearchRead, bool]:
        """Вернуть имеющийся поиск или создать новый с признаком запуска."""
        await self.repo.lock_creation()
        now = datetime.now(UTC)
        history = await self.repo.searches(_normalize(payload.category), _normalize(payload.region))
        running = next((search for search in history if search.status == SearchStatus.RUNNING), None)
        if running is not None:
            await self._record_request(running, payload, key, now)
            return await self._read(running, key, now), False
        done = next((search for search in history if search.status == SearchStatus.DONE), None)
        if (
            done is not None
            and not done.unavailable_sources
            and not payload.refresh
            and now - done.created_at < timedelta(hours=CACHE_TTL_HOURS)
        ):
            await self._record_request(done, payload, key, now)
            return await self._read(done, key, now), False
        if (
            done is not None
            and not done.unavailable_sources
            and payload.refresh
            and now - done.created_at < timedelta(minutes=REFRESH_MIN_AGE_MINUTES)
        ):
            raise ServiceError(429, ErrorCode.REFRESH_TOO_EARLY, "Обновление пока недоступно. Попробуйте позже.")
        if history and (
            (history[0].status == SearchStatus.FAILED and history[0].failure_reason != FailureReason.SOURCE_REJECTED)
            or (history[0].status == SearchStatus.DONE and history[0].unavailable_sources)
        ):
            seconds = _retry_seconds(history[0], now)
            if seconds:
                raise ServiceError(
                    429,
                    ErrorCode.RETRY_TOO_EARLY,
                    "Повтор пока недоступен. Попробуйте позже.",
                    {"Retry-After": str(seconds)},
                )
        start = datetime.combine(now.date(), datetime.min.time(), tzinfo=UTC)
        if await self.repo.count_since(start, start + timedelta(days=1)) >= settings.max_searches_per_day:
            raise ServiceError(
                429, ErrorCode.DAILY_LIMIT_EXCEEDED, "Дневной лимит поисков исчерпан. Попробуйте завтра."
            )
        if await self.repo.count_running_since(now - timedelta(minutes=STALL_TIMEOUT_MINUTES)) >= MAX_RUNNING_SEARCHES:
            raise ServiceError(
                429,
                ErrorCode.TOO_MANY_RUNNING_SEARCHES,
                "Сейчас идёт слишком много поисков. Попробуйте через пару минут.",
            )
        search = Search(
            id=uuid4(),
            category=payload.category,
            region=payload.region,
            normalized_category=_normalize(payload.category),
            normalized_region=_normalize(payload.region),
            status=SearchStatus.RUNNING,
            created_at=now,
            updated_at=now,
        )
        await self.repo.add(search)
        await self._record_request(search, payload, key, now)
        return await self._read(search, key, now), True

    async def _record_request(self, search: Search, payload: SearchCreate, key: str, now: datetime) -> None:
        await self.repo.record_request(
            SearchRequest(
                key_hash=_key_hash(key),
                normalized_category=search.normalized_category,
                normalized_region=search.normalized_region,
                search_id=search.id,
                category=payload.category,
                region=payload.region,
                requested_at=now,
            )
        )

    async def history(self, key: str) -> list[SearchHistoryEntry]:
        """Вернуть последние поиски ключа с актуальным состоянием."""
        return [
            SearchHistoryEntry(
                id=search.id,
                category=request.category,
                region=request.region,
                status=SearchStatus(search.status),
                failure_reason=FailureReason(search.failure_reason) if search.failure_reason is not None else None,
                suppliers_found=search.suppliers_found,
                requested_at=request.requested_at,
            )
            for request, search in await self.repo.history(_key_hash(key), HISTORY_LIMIT)
        ]

    async def get(self, search_id: UUID, key: str) -> SearchRead:
        """Вернуть состояние поиска и закрыть зависший поиск."""
        search = await self.repo.get(search_id)
        if search is None:
            raise NotFoundError("Поиск не найден")
        now = datetime.now(UTC)
        if search.status == SearchStatus.RUNNING and now - search.updated_at > timedelta(minutes=STALL_TIMEOUT_MINUTES):
            search.status = SearchStatus.FAILED
            search.failure_reason = FailureReason.STALLED
            search.finished_at = now
            await self.repo.save()
        return await self._read(search, key, now)

    async def _read(self, search: Search, key: str, now: datetime) -> SearchRead:
        preferences = {entry.domain: entry for entry in await self.repo.preferences(_key_hash(key))}
        suppliers = []
        for entry in await self.repo.cards(search.id):
            preference = preferences.get(entry.domain)
            suppliers.append(
                SupplierRead.model_validate(
                    {
                        **entry.card,
                        "in_shortlist": preference.in_shortlist if preference else False,
                        "note": preference.note if preference else None,
                    }
                )
            )
        suppliers.sort(key=lambda supplier: supplier.score.total, reverse=True)
        failure = None
        previous_search_id = None
        if search.status == SearchStatus.FAILED and search.failure_reason is not None:
            reason = FailureReason(search.failure_reason)
            retryable = reason != FailureReason.SOURCE_REJECTED
            failure = SearchFailure(
                reason=reason, retryable=retryable, retry_after_seconds=_retry_seconds(search, now) if retryable else 0
            )
            history = await self.repo.searches(search.normalized_category, search.normalized_region)
            previous = next(
                (
                    entry
                    for entry in history
                    if entry.status == SearchStatus.DONE and entry.created_at <= search.created_at
                ),
                None,
            )
            previous_search_id = previous.id if previous else None
        return SearchRead(
            id=search.id,
            category=search.category,
            region=search.region,
            status=SearchStatus(search.status),
            failure=failure,
            unavailable_sources=search.unavailable_sources,
            created_at=search.created_at,
            finished_at=search.finished_at,
            can_refresh=search.status == SearchStatus.DONE
            and (
                bool(search.unavailable_sources)
                or now - search.created_at >= timedelta(minutes=REFRESH_MIN_AGE_MINUTES)
            ),
            progress=SearchProgress(
                sites_total=search.sites_total,
                sites_processed=search.sites_processed,
                suppliers_found=search.suppliers_found,
                not_suppliers=search.not_suppliers,
                failed_sites=search.failed_sites,
            ),
            suppliers=suppliers,
            previous_search_id=previous_search_id,
        )

    async def shortlist(self, key: str) -> list[SupplierRead]:
        """Вернуть последние карточки отмеченных доменов ключа."""
        suppliers = []
        for preference in await self.repo.preferences(_key_hash(key)):
            if preference.in_shortlist:
                card = await self.repo.latest_card(preference.domain)
                if card is not None:
                    suppliers.append(
                        SupplierRead.model_validate({**card.card, "in_shortlist": True, "note": preference.note})
                    )
        return suppliers

    async def update_preference(
        self, key: str, domain: str, *, shortlist: bool | None = None, note: str | None = None
    ) -> None:
        """Изменить отметку либо заметку домена."""
        if (shortlist is True or note is not None) and await self.repo.latest_card(domain) is None:
            raise NotFoundError("Поставщик не найден")
        key_hash = _key_hash(key)
        updates: dict[str, bool | str | None] = {}
        if shortlist is not None:
            updates["in_shortlist"] = shortlist
        if note is not None:
            updates["note"] = note or None
        if shortlist is False and await self.repo.preference(key_hash, domain) is None:
            return
        await self.repo.upsert_preference(key_hash, domain, updates)
