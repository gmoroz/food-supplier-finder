"""Глобальные обработчики ошибок API."""

import logging

import starlette.exceptions as starlette_exceptions
from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette import status as starlette_status
from starlette.responses import Response
from starlette.routing import Match

from app.const.http import (
    INTERNAL_ERROR_MESSAGE,
    METHOD_NOT_ALLOWED_MESSAGE,
    REGION_NOT_IN_DIRECTORY_MESSAGE,
    ROUTE_NOT_FOUND_MESSAGE,
    SECURITY_HEADERS,
    VALIDATION_ERROR_MESSAGE,
)
from app.enums import ErrorCode
from app.services.exceptions import ServiceError

logger = logging.getLogger(__name__)

_PROBE_METHODS = ("GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS")


def collect_allowed_methods(request: Request) -> list[str]:
    """Собрать методы, для которых путь даёт полный match (Allow при 405)."""
    allowed: list[str] = []
    for method in _PROBE_METHODS:
        scope = dict(request.scope)
        scope["method"] = method
        for route in request.app.router.routes:
            match, _child = route.matches(scope)
            if match == Match.FULL:
                allowed.append(method)
                break
    if "GET" in allowed and "HEAD" not in allowed:
        allowed.insert(allowed.index("GET") + 1, "HEAD")
    return allowed


async def service_error_handler(_request: Request, error: Exception) -> JSONResponse:
    """Преобразовать доменную ошибку в единый JSON-ответ."""
    if not isinstance(error, ServiceError):
        raise error
    return JSONResponse(
        status_code=error.status_code,
        content={"error_code": error.error_code, "message": error.message_key},
        headers=error.headers,
    )


async def http_error_handler(request: Request, error: Exception) -> Response:
    """Преобразовать HTTP-ошибку Starlette в единый JSON-ответ."""
    if not isinstance(error, starlette_exceptions.HTTPException):
        raise error
    if error.status_code == starlette_status.HTTP_404_NOT_FOUND:
        return JSONResponse(
            status_code=error.status_code,
            content={"error_code": ErrorCode.NOT_FOUND, "message": ROUTE_NOT_FOUND_MESSAGE},
            headers=error.headers,
        )
    if error.status_code == starlette_status.HTTP_405_METHOD_NOT_ALLOWED:
        headers = dict(error.headers or {})
        headers["Allow"] = ", ".join(collect_allowed_methods(request))
        return JSONResponse(
            status_code=error.status_code,
            content={
                "error_code": ErrorCode.METHOD_NOT_ALLOWED,
                "message": METHOD_NOT_ALLOWED_MESSAGE,
            },
            headers=headers,
        )
    if error.status_code >= starlette_status.HTTP_500_INTERNAL_SERVER_ERROR:
        return JSONResponse(
            status_code=error.status_code,
            content={"error_code": ErrorCode.INTERNAL_ERROR, "message": INTERNAL_ERROR_MESSAGE},
            headers=error.headers,
        )
    return JSONResponse(
        status_code=error.status_code,
        content={"error_code": ErrorCode.VALIDATION_ERROR, "message": VALIDATION_ERROR_MESSAGE},
        headers=error.headers,
    )


async def validation_error_handler(_request: Request, error: Exception) -> JSONResponse:
    """Преобразовать ошибку Pydantic в единый JSON-ответ."""
    if not isinstance(error, RequestValidationError):
        raise error
    message = VALIDATION_ERROR_MESSAGE
    if any(
        entry["type"] == "value_error" and str(entry.get("ctx", {}).get("error")) == REGION_NOT_IN_DIRECTORY_MESSAGE
        for entry in error.errors()
    ):
        message = REGION_NOT_IN_DIRECTORY_MESSAGE
    return JSONResponse(
        status_code=422,
        content={"error_code": ErrorCode.VALIDATION_ERROR, "message": message},
    )


async def unhandled_error_handler(_request: Request, error: Exception) -> JSONResponse:
    """Преобразовать необработанное исключение в единый JSON 500 без деталей."""
    logger.exception("Unhandled error", exc_info=error)
    return JSONResponse(
        status_code=starlette_status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"error_code": ErrorCode.INTERNAL_ERROR, "message": INTERNAL_ERROR_MESSAGE},
        headers=SECURITY_HEADERS,
    )
