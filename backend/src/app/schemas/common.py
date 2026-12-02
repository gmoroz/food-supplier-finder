"""Общие API-схемы."""

from typing import Annotated

from pydantic import AfterValidator, BaseModel

from app.enums import ErrorCode


def _reject_nul(value: str) -> str:
    if "\x00" in value:
        raise ValueError("NUL characters are not allowed")
    return value


NulFreeString = Annotated[str, AfterValidator(_reject_nul)]


class ErrorRead(BaseModel):
    """Единый формат ошибки API."""

    error_code: ErrorCode
    message: str
