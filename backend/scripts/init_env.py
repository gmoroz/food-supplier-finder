"""Создать .env python-api со свободными хост-портами."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from env import allocate_ports, update_env

logger = logging.getLogger(__name__)


def main() -> int:
    """Создать или дополнить .env и вернуть код завершения."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--project-root", type=Path, required=True)
    parser.add_argument("--directory", type=Path)
    parser.add_argument("--free-ports", type=int, metavar="COUNT")
    arguments = parser.parse_args()

    if arguments.free_ports is not None:
        for port in allocate_ports(arguments.project_root, arguments.free_ports):
            logger.info("%s", port)
        return 0
    if arguments.directory is None:
        parser.error("--directory обязателен без --free-ports")

    update_env(arguments.project_root, arguments.directory)
    logger.info("python-api-init-env: %s обновлён без замены существующих значений", arguments.directory / ".env")
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    raise SystemExit(main())
