"""Запуск Python-команды исключительно на тестовой БД."""

import os
import sys
from pathlib import Path

from env import load_env_file


def main() -> None:
    """Подставить TEST_DB_URL и передать аргументы текущему Python-процессу."""
    load_env_file(Path(__file__).resolve().parents[2] / ".env")
    test_url = os.environ.get("TEST_DB_URL")
    if not test_url:
        raise SystemExit("нет TEST_DB_URL — выполните make python-api-init-env")
    if test_url == os.environ.get("DB_URL"):
        raise SystemExit("TEST_DB_URL совпадает с DB_URL — тестовая БД должна быть отдельной")
    os.environ["DB_URL"] = test_url
    os.execv(sys.executable, [sys.executable, *sys.argv[1:]])


if __name__ == "__main__":
    main()
