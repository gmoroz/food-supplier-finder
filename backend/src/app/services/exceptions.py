"""Иерархия ошибок. Внешние исключения заворачивать в подкласс ServiceError."""

from app.const.http import CONFLICT_MESSAGE
from app.enums import ErrorCode


class ServiceError(Exception):
    """Базовая доменная ошибка: несёт код статуса, машинный код и ключ сообщения."""

    def __init__(
        self, status_code: int, error_code: str, message_key: str, headers: dict[str, str] | None = None
    ) -> None:
        self.headers = headers
        self.status_code = status_code
        self.error_code = error_code
        self.message_key = message_key
        super().__init__(f"{error_code}: {message_key}")


class NotFoundError(ServiceError):
    """Ошибка отсутствующей сущности."""

    def __init__(self, message: str = "Not found") -> None:
        super().__init__(404, ErrorCode.NOT_FOUND, message)


class ConflictError(ServiceError):
    """Ошибка конфликта сохраняемых данных."""

    def __init__(self, message: str = CONFLICT_MESSAGE) -> None:
        super().__init__(409, ErrorCode.CONFLICT, message)


class ValidationServiceError(ServiceError):
    """Ошибка доменной валидации."""

    def __init__(self, message: str) -> None:
        super().__init__(422, ErrorCode.VALIDATION_ERROR, message)
