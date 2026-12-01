"""Доменные перечисления."""

from enum import StrEnum


class ErrorCode(StrEnum):
    """Машинный код ошибки API."""

    NOT_FOUND = "not_found"
    VALIDATION_ERROR = "validation_error"
    METHOD_NOT_ALLOWED = "method_not_allowed"
    CONFLICT = "conflict"
    INTERNAL_ERROR = "internal_error"
