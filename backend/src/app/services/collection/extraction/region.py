"""Определение региона поставщика по справочнику."""

import re
from functools import lru_cache

from app.enums import DeliveryToRegion, RegionMatch
from app.schemas.regions import normalize_region, region_options


@lru_cache(maxsize=1)
def _regions() -> dict[str, set[str]]:
    regions: dict[str, set[str]] = {}
    for option in region_options():
        regions.setdefault(normalize_region(option.name), set()).add(option.region or option.name)
    return regions


def _lookup(value: str) -> str | None:
    normalized = normalize_region(value).strip(" .")
    normalized = re.sub(r"^(?:г\.|город\s+)\s*", "", normalized)
    normalized = re.sub(r"\s+обл\.?$", " область", normalized)
    normalized = re.sub(r"^респ\.?\s+", "республика ", normalized)
    normalized = re.sub(r"^край\s+(.+)$", r"\1 край", normalized)
    matches = _regions().get(normalized, set())
    return next(iter(matches)) if len(matches) == 1 else None


def supplier_region(city: str | None, address: str | None) -> str | None:
    """Определить субъект по городу city или компонентам address, либо вернуть None."""
    if city and (region := _lookup(city)):
        return region
    for part in (address or "").split(","):
        if region := _lookup(part):
            return region
    return None


def region_match(city: str | None, address: str | None, query: str, delivery: DeliveryToRegion) -> RegionMatch:
    """Сопоставить местоположение и доставку с субъектом запроса query."""
    supplier = supplier_region(city, address)
    requested = _lookup(query)
    equivalent = ({"Москва", "Московская область"}, {"Санкт-Петербург", "Ленинградская область"})
    if supplier and requested and (supplier == requested or any({supplier, requested} <= pair for pair in equivalent)):
        return RegionMatch.IN_REGION
    if delivery == DeliveryToRegion.YES:
        return RegionMatch.DELIVERS
    if supplier:
        return RegionMatch.OTHER_REGION
    return RegionMatch.UNKNOWN
