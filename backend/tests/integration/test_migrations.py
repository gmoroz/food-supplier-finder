"""Миграции через настоящий Alembic и пароль с URL-экранированием."""

import asyncio
import os
import sys
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncEngine

from app.config import settings

pytestmark = pytest.mark.integration


async def test_alembic_with_percent_encoded_password_creates_tables(transaction_engine: AsyncEngine) -> None:
    """SQLAlchemy получает исходный DSN после интерполяции Alembic ConfigParser."""
    async with transaction_engine.begin() as connection:
        await connection.execute(text("CREATE ROLE migration_percent LOGIN PASSWORD 'P@ss%w'"))
        await connection.execute(text("CREATE SCHEMA AUTHORIZATION migration_percent"))
        await connection.execute(text("ALTER ROLE migration_percent SET search_path TO migration_percent"))
    try:
        root = Path(__file__).resolve().parents[2]
        url = make_url(str(settings.db_url)).set(username="migration_percent", password="P@ss%w")
        process = await asyncio.create_subprocess_exec(
            sys.executable,
            "-m",
            "alembic",
            "upgrade",
            "head",
            cwd=root,
            env={**os.environ, "DB_URL": url.render_as_string(hide_password=False)},
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await process.communicate()
        assert process.returncode == 0, (stdout + stderr).decode()
        async with transaction_engine.connect() as connection:
            revision = await connection.scalar(text("SELECT version_num FROM migration_percent.alembic_version"))

            table = await connection.scalar(text("SELECT to_regclass('migration_percent.items')"))

        assert revision == "0001"

        assert table == "migration_percent.items"

    finally:
        async with transaction_engine.begin() as connection:
            await connection.execute(text("DROP SCHEMA migration_percent CASCADE"))
            await connection.execute(text("DROP ROLE migration_percent"))
