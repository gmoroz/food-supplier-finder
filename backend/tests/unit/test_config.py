"""Unit-тесты Settings и prod-guard."""

from pathlib import Path

import pytest
from pydantic import PostgresDsn, SecretStr, TypeAdapter, ValidationError

from app.config import Settings

# В локальном режиме сервисы необязательны, а в production их отсутствие блокирует запуск.
DEBUG_SETTINGS_VALUES: dict[str, object] = {
    "debug": True,
    "db_url": "postgresql://app:localdev@127.0.0.1:45432/app",
    "yandex_search_api_key": "",
    "llm_base_url": "",
    "llm_api_key": "",
    "llm_model": "",
    "access_keys": frozenset(),
    "max_searches_per_day": 50,
    "max_inquiries_per_day": 100,
}

# Боевой запуск: все обязательные значения заданы и проходят проверки.
PRODUCTION_SETTINGS_VALUES: dict[str, object] = {
    "debug": False,
    "db_url": "postgresql://app:localdev@127.0.0.1:45432/app",
    "yandex_search_api_key": "search-key",
    "llm_base_url": "https://example.test",
    "llm_api_key": "llm-key",
    "llm_model": "model",
    "access_keys": frozenset({"a" * 32}),
    "max_searches_per_day": 50,
    "max_inquiries_per_day": 100,
}


def test_settings_accepts_settings_when_debug() -> None:
    """DEBUG разрешает пустые значения внешних сервисов."""
    settings = Settings.model_validate(DEBUG_SETTINGS_VALUES)

    assert settings.debug is True
    assert settings.async_db_url.startswith("postgresql+asyncpg://")


def test_settings_empty_static_dir_is_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    """Пустой STATIC_DIR не становится Path('') и cwd."""
    monkeypatch.setenv("STATIC_DIR", "")
    settings = Settings.model_validate(DEBUG_SETTINGS_VALUES)

    assert settings.static_dir is None


def test_settings_static_dir_keeps_nonempty_path(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Непустой STATIC_DIR остаётся каталогом."""
    monkeypatch.setenv("STATIC_DIR", str(tmp_path))
    settings = Settings.model_validate(DEBUG_SETTINGS_VALUES)

    assert settings.static_dir == tmp_path


@pytest.mark.parametrize(
    "field_name",
    [
        "yandex_search_api_key",
        "llm_base_url",
        "llm_api_key",
        "llm_model",
        "access_keys",
        "max_searches_per_day",
        "max_inquiries_per_day",
    ],
)
def test_settings_new_fields_are_required(field_name: str, monkeypatch: pytest.MonkeyPatch) -> None:
    environment_names = {
        "yandex_search_api_key": "YANDEX_SEARCH_API_KEY",
        "llm_base_url": "LLM_BASE_URL",
        "llm_api_key": "LLM_API_KEY",
        "llm_model": "LLM_MODEL",
        "access_keys": "ACCESS_KEYS",
        "max_searches_per_day": "MAX_SEARCHES_PER_DAY",
        "max_inquiries_per_day": "MAX_INQUIRIES_PER_DAY",
    }
    monkeypatch.setitem(Settings.model_config, "env_file", Path("/dev/null"))
    monkeypatch.delenv(environment_names[field_name], raising=False)

    with pytest.raises(ValidationError):
        Settings()


@pytest.mark.parametrize(
    ("field_name", "invalid_value", "environment_name"),
    [
        ("yandex_search_api_key", "", "YANDEX_SEARCH_API_KEY"),
        ("llm_base_url", "", "LLM_BASE_URL"),
        ("llm_api_key", "", "LLM_API_KEY"),
        ("llm_model", "", "LLM_MODEL"),
        ("access_keys", frozenset(), "ACCESS_KEYS"),
        ("access_keys", frozenset({"short"}), "ACCESS_KEYS"),
        ("max_searches_per_day", 0, "MAX_SEARCHES_PER_DAY"),
        ("max_inquiries_per_day", 0, "MAX_INQUIRIES_PER_DAY"),
    ],
)
def test_settings_rejects_invalid_new_fields_without_debug(
    field_name: str,
    invalid_value: object,
    environment_name: str,
) -> None:
    with pytest.raises(ValidationError, match=environment_name):
        Settings.model_validate({**PRODUCTION_SETTINGS_VALUES, field_name: invalid_value})


def test_settings_accepts_empty_new_fields_when_debug() -> None:
    settings = Settings.model_validate({**DEBUG_SETTINGS_VALUES, "max_searches_per_day": 0, "max_inquiries_per_day": 0})

    assert settings.access_keys == frozenset()
    assert settings.max_searches_per_day == 0
    assert settings.max_inquiries_per_day == 0


def test_settings_parses_access_keys_as_json_environment_value(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ACCESS_KEYS", '["access-key-one","access-key-two"]')
    settings = Settings(
        _env_file=None,
        debug=True,
        db_url=TypeAdapter(PostgresDsn).validate_python("postgresql://app:localdev@127.0.0.1:45432/app"),
        yandex_search_api_key=SecretStr(""),
        llm_base_url="",
        llm_api_key=SecretStr(""),
        llm_model="",
        max_searches_per_day=50,
        max_inquiries_per_day=100,
    )

    assert settings.access_keys == frozenset({"access-key-one", "access-key-two"})
