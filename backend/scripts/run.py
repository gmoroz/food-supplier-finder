"""Запустить python-api после загрузки его dotenv-файла."""

from __future__ import annotations

import logging
import os
from pathlib import Path

import uvicorn
from env import load_env_file

logger = logging.getLogger(__name__)


def main() -> None:
    """Загрузить .env и запустить uvicorn в foreground."""
    env_file = Path(__file__).resolve().parents[1] / ".env"
    try:
        load_env_file(env_file)
    except FileNotFoundError as error:
        raise SystemExit(str(error)) from error

    raw_port = os.environ.get("PORT", "")
    if not raw_port:
        raise SystemExit("нет PORT в окружении/.env — выполните make python-api-init-env")
    try:
        port = int(raw_port)
    except ValueError as error:
        raise SystemExit("PORT должен быть целым числом — выполните make python-api-init-env") from error
    logger.info("python-api-run: запуск на порту %s", port)
    uvicorn.run("app.main:app", host="0.0.0.0", port=port, reload=True)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    main()
