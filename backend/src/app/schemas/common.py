"""Общие API-схемы."""

from pydantic import BaseModel, ConfigDict

from app.enums import ErrorCode


class InputSchema(BaseModel):
    """Общая нормализация входных строк."""

    model_config = ConfigDict(str_strip_whitespace=True)


class OrmSchema(BaseModel):
    """Схема, читаемая из ORM-объекта."""

    model_config = ConfigDict(from_attributes=True)


class ListResponse[T](BaseModel):
    """Единый ответ списочного endpoint."""

    items: list[T]
    total: int


class ErrorRead(BaseModel):
    """Единый формат ошибки API."""

    error_code: ErrorCode
    message: str
