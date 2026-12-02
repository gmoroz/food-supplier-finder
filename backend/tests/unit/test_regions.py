"""Проверки нормализации и состава справочника."""

from app.schemas.regions import normalize_region, region_names, region_options


def test_normalize_region_folds_case_whitespace_and_yo() -> None:
    assert normalize_region("  СВЕРДЛОВСКАЯ   ОБЛАСТЬ  ") == "свердловская область"
    assert normalize_region(" ОрЁл ") == "орел"
    assert region_names()["орел"] == "Орёл"


def test_regions_contain_cities_at_all_csv_levels() -> None:
    options = {(option.name, option.region) for option in region_options()}
    assert ("Дмитров", "Московская область") in options
    assert ("Урус-Мартан", "Чеченская Республика") in options
    assert ("Москва", None) in options
    assert all(name for name, _region in options)
