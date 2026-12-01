"""Схемы ответов поиска."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.const.searches import (
    CATEGORY_MAX_LENGTH,
    CATEGORY_MIN_LENGTH,
    NOTE_MAX_LENGTH,
    REGION_MAX_LENGTH,
    REGION_MIN_LENGTH,
)
from app.enums import CandidateOrigin, FailureReason, SearchStatus
from app.schemas.collection import SupplierCard


class SearchCreate(BaseModel):
    """Категория и регион нового поиска."""

    model_config = ConfigDict(str_strip_whitespace=True)

    category: str = Field(min_length=CATEGORY_MIN_LENGTH, max_length=CATEGORY_MAX_LENGTH)
    region: str = Field(min_length=REGION_MIN_LENGTH, max_length=REGION_MAX_LENGTH)
    refresh: bool = False


class SearchFailure(BaseModel):
    """Причина отказа и доступность повтора."""

    reason: FailureReason
    retryable: bool
    retry_after_seconds: int


class SearchProgress(BaseModel):
    """Счётчики обработки сайтов."""

    sites_total: int
    sites_processed: int
    suppliers_found: int
    not_suppliers: int
    failed_sites: int


class SupplierRead(SupplierCard):
    """Карточка поставщика с отметкой и заметкой."""

    in_shortlist: bool
    note: str | None


class SearchRead(BaseModel):
    """Состояние и результат поиска."""

    id: UUID
    category: str
    region: str
    status: SearchStatus
    failure: SearchFailure | None
    unavailable_sources: list[CandidateOrigin]
    created_at: datetime
    finished_at: datetime | None
    can_refresh: bool
    progress: SearchProgress
    suppliers: list[SupplierRead]
    previous_search_id: UUID | None


class NoteWrite(BaseModel):
    """Текст заметки о поставщике."""

    text: str = Field(max_length=NOTE_MAX_LENGTH)


class ScoringRead(BaseModel):
    """Веса компонентов рейтинга."""

    weights: dict[str, int]
