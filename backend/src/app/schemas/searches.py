"""Схемы ответов поиска."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.const.http import REGION_NOT_IN_DIRECTORY_MESSAGE
from app.const.searches import (
    CATEGORY_MAX_LENGTH,
    CATEGORY_MIN_LENGTH,
    NOTE_MAX_LENGTH,
    REGION_MAX_LENGTH,
    REGION_MIN_LENGTH,
)
from app.enums import CandidateOrigin, FailureReason, SearchStatus
from app.schemas.collection import SupplierCard
from app.schemas.common import NulFreeString
from app.schemas.regions import normalize_region, region_names


class SearchCreate(BaseModel):
    """Категория и регион нового поиска."""

    model_config = ConfigDict(str_strip_whitespace=True)

    category: NulFreeString = Field(min_length=CATEGORY_MIN_LENGTH, max_length=CATEGORY_MAX_LENGTH)
    region: NulFreeString = Field(min_length=REGION_MIN_LENGTH, max_length=REGION_MAX_LENGTH)
    refresh: bool = False

    @field_validator("region", mode="before")
    @classmethod
    def canonical_region(_cls, value: object) -> object:
        """Вернуть каноническое название региона value из справочника."""
        if not isinstance(value, str):
            return value
        canonical = region_names().get(normalize_region(value))
        if canonical is None:
            raise ValueError(REGION_NOT_IN_DIRECTORY_MESSAGE)
        return canonical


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


class SearchHistoryEntry(BaseModel):
    """Последний запрос и актуальное состояние поиска."""

    id: UUID
    category: str
    region: str
    status: SearchStatus
    failure_reason: FailureReason | None = None
    suppliers_found: int
    requested_at: datetime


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

    text: NulFreeString = Field(max_length=NOTE_MAX_LENGTH)


class ScoringRead(BaseModel):
    """Веса компонентов рейтинга."""

    weights: dict[str, int]
