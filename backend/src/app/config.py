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
        return self


settings = Settings()
