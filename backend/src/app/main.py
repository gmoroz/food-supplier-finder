"""FastAPI-приложение."""

import logging
import stat
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
import starlette.exceptions as starlette_exceptions
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.staticfiles import StaticFiles
from starlette import status as starlette_status
from starlette.concurrency import run_in_threadpool
from starlette.responses import FileResponse, Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.api import api_router
from app.api.error_handlers import (
    http_error_handler,
    service_error_handler,
    unhandled_error_handler,
    validation_error_handler,
)
from app.config import settings
from app.const.http import API_PREFIX, SECURITY_HEADERS
from app.const.logs import LOG_FORMAT
from app.schemas.common import ErrorRead
from app.services.collection.collector import CollectionPipeline
from app.services.collection.extraction import LlmFactExtractor
from app.services.collection.pages.loader import HttpSiteLoader
from app.services.collection.registry import EgrulRegistry
from app.services.collection.registry.declarations import DeclarationsRegistry
from app.services.collection.sources.productcenter import ProductCenterSource
from app.services.collection.sources.yandex import YandexSource
from app.services.exceptions import ServiceError
from app.services.llm import LlmClient
from app.services.searches.collection import stop_collections


class ConvertHeadToGetMiddleware:
    """Обработать HEAD как GET без тела, как это делает Starlette Route."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] != "HEAD":
            await self.app(scope, receive, send)
            return

        get_scope = dict(scope)
        get_scope["method"] = "GET"
        body_sent = False

        async def send_without_body(message: Message) -> None:
            nonlocal body_sent
            if message["type"] == "http.response.body":
                if body_sent:
                    return
                body_sent = True
                await send({"type": "http.response.body", "body": b"", "more_body": False})
                return
            await send(message)

        await self.app(get_scope, receive, send_without_body)


def _static_skipped(path: str) -> bool:
    """Вернуть True, если путь принадлежит /api или /health и статику отдавать нельзя."""
    return path == "/api" or path.startswith("/api/") or path == "/health" or path.startswith("/health/")


async def _file_response(request: Request, static_dir: Path) -> Response | None:
    """Вернуть файл внутри каталога статики либо None, если путь снаружи или файла нет."""
    files = StaticFiles(directory=static_dir, check_dir=False)
    try:
        full_path, stat_result = await run_in_threadpool(files.lookup_path, files.get_path(request.scope))
    except (OSError, ValueError):
        return None
    if stat_result is None or not stat.S_ISREG(stat_result.st_mode):
        return None
    return files.file_response(full_path, stat_result, request.scope)


async def _static_response(request: Request, static_dir: Path | None) -> Response | None:
    """Отдать файл или index.html для GET/HEAD вне /api и /health."""
    if static_dir is None or request.method not in {"GET", "HEAD"}:
        return None
    path = request.scope["path"]
    if _static_skipped(path):
        return None
    served = await _file_response(request, static_dir)
    if served is not None:
        return served
    segment = path.rstrip("/").rsplit("/", 1)[-1]
    if "." in segment:
        return None
    index = static_dir / "index.html"
    if not await run_in_threadpool(index.is_file):
        return None
    return FileResponse(index)


def create_app() -> FastAPI:
    """Собрать API и обработчики ошибок."""
    static_dir = settings.static_dir

    @asynccontextmanager
    async def lifespan(_application: FastAPI) -> AsyncIterator[None]:
        """Настроить логи процесса сервера и отказать в старте, если задан STATIC_DIR без index.html."""
        # uvicorn и gunicorn настраивают только свои логгеры: без обработчика у root INFO модулей app теряется,
        # а WARNING печатается без времени и уровня. Уже настроенный root (pytest, конфиг проекта) не трогается.
        if not logging.getLogger().handlers:
            logging.basicConfig(format=LOG_FORMAT)
            logging.getLogger("app").setLevel(logging.INFO)
        if static_dir is not None and not await run_in_threadpool((static_dir / "index.html").is_file):
            raise RuntimeError(f"STATIC_DIR '{static_dir}' не содержит index.html")
        async with httpx.AsyncClient() as client:
            llm = LlmClient(client, settings.llm_base_url, settings.llm_api_key, settings.llm_model)
            _application.state.inquiry_llm = llm
            _application.state.supplier_collector = CollectionPipeline(
                [
                    YandexSource(client, settings.yandex_search_api_key.get_secret_value()),
                    ProductCenterSource(client),
                ],
                HttpSiteLoader(client),
                LlmFactExtractor(llm),
                EgrulRegistry(client),
                DeclarationsRegistry(client),
            )
            try:
                yield
            finally:
                await stop_collections()

    async def handle_http_exception(request: Request, error: Exception) -> Response:
        """Отдать статику на 404 либо единый JSON-ответ HTTP-ошибки."""
        if (
            isinstance(error, starlette_exceptions.HTTPException)
            and error.status_code == starlette_status.HTTP_404_NOT_FOUND
        ):
            static_response = await _static_response(request, static_dir)
            if static_response is not None:
                return static_response
        return await http_error_handler(request, error)

    application = FastAPI(
        title="food-supplier-finder",
        openapi_url="/openapi.json" if settings.debug else None,
        docs_url="/docs" if settings.debug else None,
        redoc_url=None,
        lifespan=lifespan,
    )
    application.add_exception_handler(ServiceError, service_error_handler)
    application.add_exception_handler(RequestValidationError, validation_error_handler)
    application.add_exception_handler(starlette_exceptions.HTTPException, handle_http_exception)
    application.add_exception_handler(Exception, unhandled_error_handler)

    @application.middleware("http")
    async def add_security_headers(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        """Добавить security-заголовки на каждый ответ приложения."""
        response = await call_next(request)
        for header_name, header_value in SECURITY_HEADERS.items():
            response.headers[header_name] = header_value
        return response

    application.include_router(
        api_router,
        prefix=API_PREFIX,
        responses={status_code: {"model": ErrorRead} for status_code in (404, 409, 422, 500)},
    )

    @application.get("/health")
    async def health() -> dict[str, str]:
        """Вернуть признак готовности процесса."""
        return {"status": "ok"}

    application.add_middleware(ConvertHeadToGetMiddleware)
    return application


app = create_app()
