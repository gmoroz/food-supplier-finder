"""Собрать справочник из https://github.com/hflabs/city (CC BY-SA 4.0)."""

import argparse
import csv
import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def main() -> None:
    """Собрать JSON из переданного пути к city.csv."""
    parser = argparse.ArgumentParser()
    parser.add_argument("csv_path", type=Path)
    args = parser.parse_args()
    with args.csv_path.open(encoding="utf-8", newline="") as source:
        rows = list(csv.DictReader(source))
    types = {
        "Респ": "Республика",
        "край": "край",
        "обл": "область",
        "АО": "автономный округ",
        "Аобл": "автономная область",
    }
    federal_cities = {"Москва", "Санкт-Петербург", "Севастополь"}
    cities: set[tuple[str, str | None]] = set()
    regions: set[str] = set()
    for row in rows:
        name = row["region"]
        kind = row["region_type"]
        city = row["settlement"] if row["settlement_type"] == "г" else row["city"]
        city = city or (row["area"] if row["area_type"] == "г" else name)
        if name in federal_cities:
            region = None if city == name else name
        elif kind == "Чувашия":
            region = f"{name} - Чувашия"
        elif name == "Кемеровская область - Кузбасс":
            region = name
        elif name == "Ханты-Мансийский Автономный округ - Югра":
            region = "Ханты-Мансийский автономный округ - Югра"
        elif kind == "Респ" and name in {"Кабардино-Балкарская", "Карачаево-Черкесская", "Удмуртская", "Чеченская"}:
            region = f"{name} Республика"
        elif kind == "Респ":
            region = f"{types[kind]} {name}"
        else:
            region = f"{name} {types[kind]}"
        if region is not None and region not in federal_cities:
            regions.add(region)
        if (city, region) in cities:
            logger.warning("Дубликат: %s, %s; адрес: %s", city, region, row["address"])
        cities.add((city, region))
    options = [{"name": name, "region": region} for name, region in cities]
    options.extend({"name": region, "region": None} for region in regions)
    options.sort(key=lambda option: (option["name"].casefold().replace("ё", "е"), option["region"] or ""))
    target = Path(__file__).resolve().parents[1] / "src/app/regions.json"
    target.write_text(json.dumps(options, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    logger.warning(
        "Строк CSV: %s; городов: %s; дубликатов: %s; субъектов: %s",
        len(rows),
        len(cities),
        len(rows) - len(cities),
        len(regions) + len(federal_cities),
    )


if __name__ == "__main__":
    main()
