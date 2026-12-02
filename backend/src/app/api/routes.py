"""Доступ к сервису и настройки рейтинга."""

from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Response

from app.api.dependencies import AccessKeyDep, CollectorDep, InquiryServiceDep, SearchServiceDep, access_key_dependency
from app.const.scoring import SCORE_WEIGHTS
from app.schemas.common import ErrorRead, NulFreeString
from app.schemas.inquiry import InquiryCreate, InquiryRead
from app.schemas.regions import RegionOption, region_options
from app.schemas.searches import NoteWrite, ScoringRead, SearchCreate, SearchHistoryEntry, SearchRead, SupplierRead
from app.services.searches.collection import start_collection

router = APIRouter(dependencies=[access_key_dependency])


@router.get("/access", status_code=204)
async def access() -> Response:
    """Подтвердить действительность ключа доступа."""
    return Response(status_code=204)


@router.get("/scoring")
async def scoring() -> ScoringRead:
    """Вернуть веса компонентов рейтинга."""
    return ScoringRead(weights=SCORE_WEIGHTS)


@router.get("/regions")
async def regions() -> list[RegionOption]:
    """Вернуть допустимые города и регионы."""
    return region_options()


@router.post("/searches")
async def create_search(
    payload: SearchCreate,
    key: AccessKeyDep,
    service: SearchServiceDep,
    collector: CollectorDep,
    background: BackgroundTasks,
) -> SearchRead:
    """Создать поиск или вернуть результат по payload и ключу."""
    search, created = await service.create(payload, key)
    if created:
        background.add_task(start_collection, search.id, search.category, search.region, collector)
    return search


@router.get("/searches")
async def read_search_history(key: AccessKeyDep, service: SearchServiceDep) -> list[SearchHistoryEntry]:
    """Вернуть историю поисков ключа."""
    return await service.history(key)


@router.get("/searches/{search_id}")
async def read_search(search_id: UUID, key: AccessKeyDep, service: SearchServiceDep) -> SearchRead:
    """Вернуть состояние поиска по search_id и ключу."""
    return await service.get(search_id, key)


@router.get("/shortlist")
async def read_shortlist(key: AccessKeyDep, service: SearchServiceDep) -> list[SupplierRead]:
    """Вернуть шорт-лист владельца ключа."""
    return await service.shortlist(key)


@router.put("/shortlist/{domain}", status_code=204)
async def add_to_shortlist(domain: NulFreeString, key: AccessKeyDep, service: SearchServiceDep) -> Response:
    """Отметить поставщика domain для ключа."""
    await service.update_preference(key, domain, shortlist=True)
    return Response(status_code=204)


@router.delete("/shortlist/{domain}", status_code=204)
async def remove_from_shortlist(domain: NulFreeString, key: AccessKeyDep, service: SearchServiceDep) -> Response:
    """Удалить отметку поставщика domain для ключа."""
    await service.update_preference(key, domain, shortlist=False)
    return Response(status_code=204)


@router.put("/notes/{domain}", status_code=204)
async def write_note(
    domain: NulFreeString, payload: NoteWrite, key: AccessKeyDep, service: SearchServiceDep
) -> Response:
    """Сохранить заметку payload для domain и ключа."""
    await service.update_preference(key, domain, note=payload.text)
    return Response(status_code=204)


@router.post("/suppliers/{domain}/inquiry", responses={503: {"model": ErrorRead}})
async def create_inquiry(
    domain: NulFreeString, payload: InquiryCreate, key: AccessKeyDep, service: InquiryServiceDep
) -> InquiryRead:
    """Создать черновик письма поставщику по домену и параметрам закупки."""
    return await service.create(domain, payload, key)
