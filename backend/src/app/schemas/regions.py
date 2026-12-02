"""Справочник городов и регионов."""

import json
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel


class RegionOption(BaseModel):
    """Название города или субъекта и субъект города."""

    name: str
    region: str | None


def normalize_region(value: str) -> str:
    """Нормализовать название value для поиска по справочнику."""
    return " ".join(value.casefold().replace("ё", "е").split())


@lru_cache(maxsize=1)
def region_options() -> list[RegionOption]:
    """Загрузить и вернуть справочник один раз на процесс."""
    path = Path(__file__).resolve().parents[1] / "regions.json"
    return [RegionOption.model_validate(option) for option in json.loads(path.read_text(encoding="utf-8"))]


@lru_cache(maxsize=1)
def region_names() -> dict[str, str]:
    """Вернуть соответствие нормализованных названий каноническим."""
    return {normalize_region(option.name): option.name for option in region_options()}
