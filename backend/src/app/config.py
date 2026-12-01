"""Конфигурация приложения из окружения и dotenv-файлов."""

from pathlib import Path

from pydantic import PostgresDsn, SecretStr, computed_field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.const.auth import DEVELOPMENT_SECRET_KEYS, MIN_SECRET_KEY_LENGTH


class Settings(BaseSettings):
    """Настройки backend с production-проверкой секрета."""

    model_config = SettingsConfigDict(
        env_file=(".env.example", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    debug: bool
    db_url: PostgresDsn
    secret_key: SecretStr
    yandex_search_api_key: SecretStr
    yandex_folder_id: str
    llm_base_url: str
    llm_api_key: SecretStr
    llm_model: str
    access_keys: frozenset[str]
    max_searches_per_day: int
    static_dir: Path | None = None

    @field_validator("static_dir", mode="before")
    @classmethod
    def _blank_static_dir_is_unset(_cls: object, value: object) -> object:
        if isinstance(value, str) and value.strip() == "":
            return None
        return value

    @computed_field  # type: ignore[prop-decorator]
    @property
    def async_db_url(self) -> str:
        """Вернуть SQLAlchemy DSN с драйвером asyncpg."""
        return str(self.db_url).replace("postgresql://", "postgresql+asyncpg://", 1)

    @model_validator(mode="after")
    def _guard_production_secret(self) -> "Settings":
        secret = self.secret_key.get_secret_value()
        if not self.debug:
            if secret in DEVELOPMENT_SECRET_KEYS:
                raise ValueError("При DEBUG=false SECRET_KEY не может содержать тестовое значение.")
            if len(secret) < MIN_SECRET_KEY_LENGTH:
                raise ValueError(f"При DEBUG=false SECRET_KEY должен быть не короче {MIN_SECRET_KEY_LENGTH} символов.")
            required_values = {
                "YANDEX_SEARCH_API_KEY": self.yandex_search_api_key.get_secret_value(),
                "YANDEX_FOLDER_ID": self.yandex_folder_id,
                "LLM_BASE_URL": self.llm_base_url,
                "LLM_API_KEY": self.llm_api_key.get_secret_value(),
                "LLM_MODEL": self.llm_model,
            }
            for variable_name, value in required_values.items():
                if not value.strip():
                    raise ValueError(f"При DEBUG=false {variable_name} не может быть пустой.")
            if not self.access_keys:
                raise ValueError("При DEBUG=false ACCESS_KEYS не может быть пустым.")
            if any(len(access_key) < MIN_SECRET_KEY_LENGTH for access_key in self.access_keys):
                raise ValueError(
                    f"При DEBUG=false каждый ключ ACCESS_KEYS должен быть не короче {MIN_SECRET_KEY_LENGTH} символов."
                )
            if self.max_searches_per_day < 1:
                raise ValueError("При DEBUG=false MAX_SEARCHES_PER_DAY должен быть не меньше 1.")
        return self


settings = Settings()
