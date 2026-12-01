"""Unit-тест экспорта OpenAPI."""

from pathlib import Path

from app.config import settings
from app.export_openapi import export_openapi


def test_export_openapi_writes_json(tmp_path: Path) -> None:
    """export_openapi создаёт JSON с путями API."""
    target = tmp_path / "openapi.json"

    export_openapi(target)

    text = target.read_text(encoding="utf-8")
    assert "/health" in text
    assert '"openapi"' in text


def test_export_openapi_missing_static_dir(tmp_path: Path) -> None:
    """Экспорт OpenAPI не падает, если STATIC_DIR указывает на отсутствующий каталог."""
    settings.static_dir = tmp_path / "missing"
    try:
        target = tmp_path / "openapi.json"
        export_openapi(target)
        assert "/health" in target.read_text(encoding="utf-8")
    finally:
        settings.static_dir = None
