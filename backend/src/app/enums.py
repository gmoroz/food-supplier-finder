"""Доменные перечисления."""

from enum import StrEnum


class ErrorCode(StrEnum):
    """Машинный код ошибки API."""

    NOT_FOUND = "not_found"
    VALIDATION_ERROR = "validation_error"
    METHOD_NOT_ALLOWED = "method_not_allowed"
    INTERNAL_ERROR = "internal_error"
    UNAUTHORIZED = "unauthorized"
    DAILY_LIMIT_EXCEEDED = "daily_limit_exceeded"
    INQUIRY_LIMIT_EXCEEDED = "inquiry_limit_exceeded"
    TOO_MANY_RUNNING_SEARCHES = "too_many_running_searches"
    RETRY_TOO_EARLY = "retry_too_early"
    REFRESH_TOO_EARLY = "refresh_too_early"
    LLM_UNAVAILABLE = "llm_unavailable"


class SearchStatus(StrEnum):
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


class FailureReason(StrEnum):
    NO_CANDIDATES = "no_candidates"
    SOURCE_REJECTED = "source_rejected"
    STALLED = "stalled"
    INTERNAL_ERROR = "internal_error"


class CandidateOrigin(StrEnum):
    YANDEX = "yandex"
    PRODUCTCENTER = "productcenter"


class CategoryMatch(StrEnum):
    YES = "yes"
    PARTIAL = "partial"
    NO = "no"


class DeliveryToRegion(StrEnum):
    YES = "yes"
    NO = "no"
    UNKNOWN = "unknown"


class RegionMatch(StrEnum):
    IN_REGION = "in_region"
    DELIVERS = "delivers"
    OTHER_REGION = "other_region"
    UNKNOWN = "unknown"


class SupplierType(StrEnum):
    MANUFACTURER = "manufacturer"
    DISTRIBUTOR = "distributor"
    WHOLESALER = "wholesaler"
    UNKNOWN = "unknown"


class LegalStatus(StrEnum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    CHECK_FAILED = "check_failed"


class DeclarationStatus(StrEnum):
    FOUND = "found"
    NOT_FOUND = "not_found"
    CHECK_FAILED = "check_failed"


class SiteOutcome(StrEnum):
    SUPPLIER = "supplier"
    NOT_SUPPLIER = "not_supplier"
    FAILED = "failed"
