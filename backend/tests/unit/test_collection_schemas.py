"""Тесты схем конвейера."""

import pytest
from pydantic import ValidationError

from app.schemas.collection import Score


@pytest.mark.parametrize(
    "score_values",
    [
        {
            "relevance": 30,
            "region": 25,
            "contacts": 15,
            "terms": 15,
            "legal": 10,
            "documents": 5,
            "total": 99,
            "why": "Сумма не совпадает",
        },
    ],
)
def test_score_rejects_total_different_from_component_sum(score_values: dict[str, int | str]) -> None:
    with pytest.raises(ValidationError):
        Score.model_validate(score_values)


def test_score_accepts_total_equal_to_component_sum() -> None:
    score = Score.model_validate(
        {
            "relevance": 30,
            "region": 25,
            "contacts": 15,
            "terms": 15,
            "legal": 10,
            "documents": 5,
            "total": 100,
            "why": "Подходит",
        }
    )

    assert score.total == 100
