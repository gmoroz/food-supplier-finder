"""Unit-тесты Settings и prod-guard."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from app.config import Settings


def test_settings_accepts_dev_secret_when_debug() -> None:
    """В DEBUG разрешён короткий dev-секрет."""
    settings = Settings.model_validate(
        {
            "debug": True,
            "db_url": "postgresql://app:localdev@127.0.0.1:45432/app",
            "secret_key": "dev-secret-change-me-not-for-prod!!",
        }
    )

    assert settings.debug is True
    assert settings.async_db_url.startswith("postgresql+asyncpg://")


def test_settings_rejects_dev_secret_when_not_debug() -> None:
    """В production запрещён тестовый SECRET_KEY."""
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        Settings.model_validate(
            {
                "debug": False,
                "db_url": "postgresql://app:localdev@127.0.0.1:45432/app",
                "secret_key": "dev-secret-change-me-not-for-prod!!",
            }
        )


def test_settings_rejects_short_secret_when_not_debug() -> None:
    """В production SECRET_KEY должен быть достаточно длинным."""
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        Settings.model_validate(
            {
                "debug": False,
                "db_url": "postgresql://app:localdev@127.0.0.1:45432/app",
                "secret_key": "short-but-unique-not-in-dev-set",
            }
        )


def test_settings_empty_static_dir_is_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    """Пустой STATIC_DIR не становится Path('') и cwd."""
    monkeypatch.setenv("STATIC_DIR", "")
    settings = Settings.model_validate(
        {
            "debug": True,
            "db_url": "postgresql://app:localdev@127.0.0.1:45432/app",
            "secret_key": "dev-secret-change-me-not-for-prod!!",
        }
    )

    assert settings.static_dir is None


def test_settings_static_dir_keeps_nonempty_path(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Непустой STATIC_DIR остаётся каталогом."""
    monkeypatch.setenv("STATIC_DIR", str(tmp_path))
    settings = Settings.model_validate(
        {
            "debug": True,
            "db_url": "postgresql://app:localdev@127.0.0.1:45432/app",
            "secret_key": "dev-secret-change-me-not-for-prod!!",
        }
    )

    assert settings.static_dir == tmp_path
