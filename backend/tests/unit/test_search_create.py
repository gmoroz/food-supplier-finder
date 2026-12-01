"""Проверки входных данных поиска."""

import pytest
from pydantic import ValidationError

from app.schemas.searches import SearchCreate


@pytest.mark.parametrize(
    ("category", "region"),
    [("", "Москва"), ("a", "Москва"), ("мясо", " "), ("мясо", "я"), ("a" * 121, "Москва"), ("мясо", "a" * 81)],
)
def test_search_create_invalid_lengths_rejected(category: str, region: str) -> None:
    with pytest.raises(ValidationError):
        SearchCreate(category=category, region=region)


def test_search_create_surrounding_whitespace_stripped() -> None:
    search = SearchCreate(category=" мясо ", region=" Москва ")

    assert search.category == "мясо"
    assert search.region == "Москва"
    assert search.refresh is False
