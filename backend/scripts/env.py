"""Работа с .env и хост-портами python-api."""

from __future__ import annotations

import os
import re
import socket
from collections.abc import Iterator
from pathlib import Path
from random import SystemRandom
from secrets import token_hex

PORT_MIN = 20_000
PORT_MAX = 32_767
MAX_ALLOCATION_ATTEMPTS = 1_000
_ENV_LINE = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$")
_URL_PORT = re.compile(r":([0-9]{4,5})(?=[:/]|$)")
_EXCLUDED_PARTS = {".git", ".venv", "node_modules", "target"}


def _env_files(project_root: Path) -> Iterator[Path]:
    """Перечислить реальные dotenv-файлы проекта, исключив документацию."""
    for path in project_root.rglob("*"):
        if not path.is_file() or path.name == ".env.example":
            continue
        if any(part in _EXCLUDED_PARTS for part in path.relative_to(project_root).parts):
            continue
        if path.name == ".env" or path.name.startswith(".env."):
            yield path


def _unquote(value: str) -> str:
    """Снять внешние кавычки со значения dotenv."""
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def _env_values(path: Path) -> Iterator[str]:
    """Извлечь значения валидных присваиваний из dotenv-файла."""
    for line in path.read_text(encoding="utf-8").splitlines():
        match = _ENV_LINE.match(line)
        if match is not None:
            yield _unquote(match.group(2))


def _reserved_ports(project_root: Path) -> set[int]:
    """Собрать порты из dotenv-файлов проекта."""
    reserved: set[int] = set()
    for path in _env_files(project_root):
        for value in _env_values(path):
            if value.isdecimal():
                port = int(value)
                if PORT_MIN <= port <= PORT_MAX:
                    reserved.add(port)
            for match in _URL_PORT.finditer(value):
                port = int(match.group(1))
                if PORT_MIN <= port <= PORT_MAX:
                    reserved.add(port)
    return reserved


def _port_is_free(port: int) -> bool:
    """Проверить возможность занять IPv4-порт на loopback."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as connection:
        try:
            connection.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True


def allocate_ports(project_root: Path, count: int) -> list[int]:
    """Выделить count свободных неповторяющихся портов проекта."""
    if count < 1:
        raise ValueError("count должен быть положительным целым")
    reserved = _reserved_ports(project_root)
    allocated: list[int] = []
    random = SystemRandom()
    attempts = 0
    while len(allocated) < count:
        attempts += 1
        if attempts > MAX_ALLOCATION_ATTEMPTS:
            raise RuntimeError(f"не удалось выделить {count} свободных портов за {MAX_ALLOCATION_ATTEMPTS} попыток")
        port = random.randint(PORT_MIN, PORT_MAX)
        if port in reserved or not _port_is_free(port):
            continue
        reserved.add(port)
        allocated.append(port)
    return allocated


def load_env_file(env_file: Path) -> None:
    """Загрузить dotenv-файл, сохраняя приоритет уже заданного окружения."""
    if not env_file.is_file():
        raise FileNotFoundError(f"нет {env_file} — сначала выполните make python-api-init-env")
    for line in env_file.read_text(encoding="utf-8").splitlines():
        match = _ENV_LINE.match(line)
        if match is not None:
            os.environ.setdefault(match.group(1), _unquote(match.group(2)))


def update_env(project_root: Path, directory: Path) -> None:
    """Дополнить .env каталога ключами из примера, сохранив существующие значения."""
    example_file = directory / ".env.example"
    example = example_file.read_text(encoding="utf-8")
    env_file = directory / ".env"
    existing = env_file.read_text(encoding="utf-8") if env_file.is_file() else ""
    values = {
        match.group(1): _unquote(match.group(2))
        for line in existing.splitlines()
        if (match := _ENV_LINE.match(line)) is not None
    }
    missing_ports = [key for key in ("POSTGRES_PORT", "POSTGRES_TEST_PORT", "PORT") if key not in values]
    defaults: dict[str, str] = {"SECRET_KEY": token_hex(32)}
    if missing_ports:
        assigned = map(str, allocate_ports(project_root, len(missing_ports)))
        defaults.update(zip(missing_ports, assigned, strict=True))
    ports = values | defaults
    defaults.update(
        DB_URL=f"postgresql://app:localdev@127.0.0.1:{ports['POSTGRES_PORT']}/app",
        TEST_DB_URL=f"postgresql://app:localdev@127.0.0.1:{ports['POSTGRES_TEST_PORT']}/app_test",
    )
    additions = []
    for line in example.splitlines():
        match = _ENV_LINE.match(line)
        if match is not None and (key := match.group(1)) not in values:
            if key in {
                "SPA_PORT",
                "APP_HOST_PORT",
                "POSTGRES_USER",
                "POSTGRES_PASSWORD",
                "POSTGRES_DB",
                "POSTGRES_HOST_PORT",
                "DEPLOY_DB_URL",
            }:
                continue
            additions.append(f"{key}={defaults.get(key, match.group(2))}\n")
    if additions:
        separator = "\n" if existing and not existing.endswith("\n") else ""
        env_file.write_text(existing + separator + "".join(additions), encoding="utf-8")
