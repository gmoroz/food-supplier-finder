"""Unit-тесты иерархии ServiceError."""

from app.enums import ErrorCode
from app.services.exceptions import ConflictError, NotFoundError, ServiceError, ValidationServiceError


def test_not_found_error_carries_404() -> None:
    """NotFoundError — подкласс ServiceError с кодом 404."""
    error = NotFoundError()

    assert isinstance(error, ServiceError)
    assert error.status_code == 404
    assert error.error_code == ErrorCode.NOT_FOUND


def test_validation_service_error_carries_422() -> None:
    """ValidationServiceError несёт машинный код validation_error."""
    error = ValidationServiceError("плохо")

    assert error.status_code == 422
    assert error.error_code == ErrorCode.VALIDATION_ERROR
    assert error.message_key == "плохо"


def test_conflict_error_carries_409() -> None:
    """ConflictError несёт код 409."""
    error = ConflictError("занято")

    assert error.status_code == 409
    assert error.error_code == ErrorCode.CONFLICT
