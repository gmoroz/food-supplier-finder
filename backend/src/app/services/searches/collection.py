"""Фоновая обработка событий сборщика."""

import asyncio
import logging
from datetime import UTC, datetime
from uuid import UUID

from app.database.models.searches import SearchCard
from app.database.repositories.searches import SearchRepository
from app.database.session import get_session
from app.enums import FailureReason, SearchStatus, SiteOutcome
from app.schemas.collection import CandidatesFound, CollectionEvent
from app.services.collection.errors import NoCandidatesError, SourceRejectedError
from app.services.collection.protocols import SupplierCollector

logger = logging.getLogger(__name__)
tasks: set[asyncio.Task[None]] = set()


async def _event(search_id: UUID, event: CollectionEvent) -> None:
    async for session in get_session():
        repo = SearchRepository(session)
        search = await repo.get(search_id)
        if search is None or search.status != SearchStatus.RUNNING:
            return
        now = datetime.now(UTC)
        search.updated_at = now
        if isinstance(event, CandidatesFound):
            search.sites_total = event.total
            search.unavailable_sources = event.unavailable_sources
        else:
            search.sites_processed += 1
            if event.outcome == SiteOutcome.SUPPLIER and event.card is not None:
                search.suppliers_found += 1
                await repo.add_card(
                    SearchCard(
                        search_id=search_id,
                        domain=event.domain,
                        card=event.card.model_dump(mode="json"),
                        created_at=now,
                    )
                )
            elif event.outcome == SiteOutcome.NOT_SUPPLIER:
                search.not_suppliers += 1
            else:
                search.failed_sites += 1
        await repo.save()


async def _finish(search_id: UUID, reason: FailureReason | None) -> None:
    async for session in get_session():
        repo = SearchRepository(session)
        search = await repo.get(search_id)
        if search is not None and search.status == SearchStatus.RUNNING:
            now = datetime.now(UTC)
            search.status = SearchStatus.FAILED if reason else SearchStatus.DONE
            search.failure_reason = reason
            search.finished_at = now
            search.updated_at = now
            await repo.save()


async def _collect(search_id: UUID, category: str, region: str, collector: SupplierCollector) -> None:
    try:
        async for event in collector.collect(category, region):
            await _event(search_id, event)
    except NoCandidatesError:
        await _finish(search_id, FailureReason.NO_CANDIDATES)
    except SourceRejectedError:
        await _finish(search_id, FailureReason.SOURCE_REJECTED)
    except Exception:
        logger.exception("Ошибка сбора поставщиков для поиска %s", search_id)
        await _finish(search_id, FailureReason.INTERNAL_ERROR)
    else:
        await _finish(search_id, None)


async def start_collection(search_id: UUID, category: str, region: str, collector: SupplierCollector) -> None:
    """Запустить и удерживать задачу сбора до завершения."""
    task = asyncio.create_task(_collect(search_id, category, region, collector))
    tasks.add(task)
    task.add_done_callback(tasks.discard)


async def stop_collections() -> None:
    """Отменить и дождаться всех задач при остановке приложения."""
    pending = tuple(tasks)
    for task in pending:
        task.cancel()
    await asyncio.gather(*pending, return_exceptions=True)
