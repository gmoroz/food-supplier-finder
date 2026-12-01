"""Регрессия настройки логирования при старте приложения сервером."""

import asyncio
import logging
import re
import sys
from pathlib import Path

import pytest

from app.main import create_app

# Процесс сервера, как его готовят uvicorn и gunicorn: настроены только логгеры uvicorn, root-логгер пуст.
_SERVED_PROCESS = """
import asyncio
import logging
import logging.config

from uvicorn.config import LOGGING_CONFIG

logging.config.dictConfig(LOGGING_CONFIG)

from app.main import app


async def serve() -> None:
    async with app.router.lifespan_context(app):
        logging.getLogger("app.probe").info("проба-info")
        logging.getLogger("app.probe").warning("проба-warning")
        logging.getLogger("uvicorn.error").info("проба-uvicorn")


asyncio.run(serve())
"""
_RECORD_PATTERN = r"^\d{{4}}-\d{{2}}-\d{{2}} \d{{2}}:\d{{2}}:\d{{2}},\d{{3}} {level} app\.probe: {message}$"


async def test_served_app_logs_app_records_with_time_level_and_name() -> None:
    """INFO и WARNING модулей app выходят в stderr с временем, уровнем и именем логгера, uvicorn - один раз."""
    root = Path(__file__).resolve().parents[2]
    process = await asyncio.create_subprocess_exec(
        sys.executable,
        "-c",
        _SERVED_PROCESS,
        cwd=root,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await process.communicate()

    output = (stdout + stderr).decode()
    assert process.returncode == 0, output
    lines = stderr.decode().splitlines()
    for level, message in (("INFO", "проба-info"), ("WARNING", "проба-warning")):
        pattern = _RECORD_PATTERN.format(level=level, message=message)
        assert any(re.match(pattern, line) for line in lines), output
    assert output.count("проба-uvicorn") == 1, output


async def test_lifespan_keeps_caplog_capturing_app_records(caplog: pytest.LogCaptureFixture) -> None:
    """Настройка логирования на старте не отбирает записи app у caplog."""
    application = create_app()
    caplog.set_level(logging.INFO, logger="app")

    async with application.router.lifespan_context(application):
        logging.getLogger("app.probe").info("проба-caplog")

    assert [record.getMessage() for record in caplog.records if record.name == "app.probe"] == ["проба-caplog"]
