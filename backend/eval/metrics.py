import math
import re
from dataclasses import dataclass

from app.const.extraction import FACT_FIELDS
from app.enums import CategoryMatch
from app.schemas.collection import Fragment
from eval.labels import FactLabel, SiteLabel

VERDICTS = ("category_match", "region_match", "supplier_type")
WORDS = re.compile(r"[^\W\d_]{4,}", re.UNICODE)


@dataclass
class Counts:
    tp: int = 0
    fp: int = 0
    fn: int = 0

    def precision(self) -> tuple[float, float, float] | None:
        """Вернуть precision и 95%-интервал Уилсона, либо None без предсказаний."""
        return wilson(self.tp, self.tp + self.fp)

    def recall(self) -> tuple[float, float, float] | None:
        """Вернуть recall и 95%-интервал Уилсона, либо None без эталонных значений."""
        return wilson(self.tp, self.tp + self.fn)


@dataclass
class Report:
    accuracy: dict[str, float | None]
    matrix: dict[str, dict[str, int]]
    fields: dict[str, Counts]
    total: Counts
    verbatim: float | None


def wilson(success: int, total: int) -> tuple[float, float, float] | None:
    """Рассчитать долю и её 95%-интервал Уилсона по числу успехов и наблюдений."""
    if not total:
        return None
    proportion = success / total
    z = 1.959963984540054
    denominator = 1 + z * z / total
    center = (proportion + z * z / (2 * total)) / denominator
    radius = z * math.sqrt(proportion * (1 - proportion) / total + z * z / (4 * total * total)) / denominator
    return proportion, max(0.0, center - radius), min(1.0, center + radius)


def words(text: str) -> set[str]:
    """Вернуть нормализованные слова не короче четырёх букв."""
    return set(WORDS.findall(text.casefold().replace("ё", "е")))


def update_counts(counts: Counts, expected: FactLabel | None, predicted: FactLabel | None) -> None:
    """Добавить сравнение одного эталонного и предсказанного факта."""
    if expected is not None and predicted is not None and set(expected.fragments) & set(predicted.fragments):
        counts.tp += 1
    else:
        counts.fp += int(predicted is not None)
        counts.fn += int(expected is not None)


def score(rows: list[tuple[SiteLabel, SiteLabel, list[Fragment]]]) -> Report:
    """Подсчитать метрики сравнений меток и предсказаний с исходными фрагментами."""
    fields = {field: Counts() for field in FACT_FIELDS}
    matches = dict.fromkeys(VERDICTS, 0)
    matrix = {actual.value: {predicted.value: 0 for predicted in CategoryMatch} for actual in CategoryMatch}
    verbatim_count = 0
    predicted_count = 0
    for expected, predicted, fragments in rows:
        for field in VERDICTS:
            matches[field] += int(getattr(expected, field) == getattr(predicted, field))
        matrix[expected.category_match.value][predicted.category_match.value] += 1
        for field, counts in fields.items():
            expected_fact: FactLabel | None = getattr(expected, field)
            predicted_fact: FactLabel | None = getattr(predicted, field)
            update_counts(counts, expected_fact, predicted_fact)
            if predicted_fact is not None:
                predicted_count += 1
                text = " ".join(fragment.text for fragment in fragments if fragment.id in predicted_fact.fragments)
                verbatim_count += int(words(predicted_fact.value) <= words(text))
    total = Counts(
        tp=sum(counts.tp for counts in fields.values()),
        fp=sum(counts.fp for counts in fields.values()),
        fn=sum(counts.fn for counts in fields.values()),
    )
    return Report(
        accuracy={field: count / len(rows) if rows else None for field, count in matches.items()},
        matrix=matrix,
        fields=fields,
        total=total,
        verbatim=verbatim_count / predicted_count if predicted_count else None,
    )
