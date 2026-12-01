"""Экспорт OpenAPI-схемы в файл."""

import argparse
import json
import logging
from pathlib import Path

from app.main import create_app

logger = logging.getLogger(__name__)


def export_openapi(path: Path) -> None:
    """Записать OpenAPI JSON по указанному пути."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(create_app().openapi(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    logger.info("OpenAPI сохранён: %s", path)


def main() -> None:
    """CLI точки входа `python -m app.export_openapi`."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    arguments = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    export_openapi(arguments.path)


if __name__ == "__main__":
    main()
