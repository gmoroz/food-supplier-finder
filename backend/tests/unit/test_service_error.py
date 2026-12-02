"""Unit-тесты иерархии ServiceError."""

from app.enums import ErrorCode
from app.services.exceptions import NotFoundError, ServiceError


def test_not_found_error_carries_404() -> None:
    """NotFoundError — подкласс ServiceError с кодом 404."""
    error = NotFoundError()

    assert isinstance(error, ServiceError)
    assert error.status_code == 404
    assert error.error_code == ErrorCode.NOT_FOUND
