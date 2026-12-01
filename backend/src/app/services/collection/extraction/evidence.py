"""Проверка ссылок на фрагменты и чисел ответа модели."""

import re
from urllib.parse import quote, urldefrag

from app.const.extraction import TEXT_FRAGMENT_EDGE_LENGTH, TEXT_FRAGMENT_MAX_LENGTH
from app.schemas.collection import Fact, Fragment
from app.services.collection.extraction.models import Answer

NUMBER = re.compile(r"(?<!\w)\d+(?:[   ]\d{3})*(?:[.,]\d+)?")


def numbers(text: str) -> set[str]:
    """Нормализовать числа текста для сравнения с доказательством."""
    return {re.sub(r"[   ]", "", match).replace(",", ".") for match in NUMBER.findall(text)}


def check_answer(answer: Answer[str], fragments: dict[int, Fragment], *, check_numbers: bool) -> str | None:
    """Вернуть причину отклонения ответа либо None при подтверждении."""
    if not answer.fragments or any(fragment_id not in fragments for fragment_id in answer.fragments):
        return "номера фрагментов отсутствуют или не существуют"
    text = "\n".join(fragments[fragment_id].text for fragment_id in answer.fragments)
    if check_numbers and answer.value is not None and not numbers(answer.value) <= numbers(text):
        return "числа отсутствуют в указанных фрагментах"
    return None


def fact_from_answer(answer: Answer[str], fragments: dict[int, Fragment]) -> Fact:
    """Собрать факт из подтверждённого ответа и исходных фрагментов."""
    if answer.value is None:
        raise ValueError("Факт не содержит значения")
    selected = [fragments[fragment_id] for fragment_id in answer.fragments]
    text = selected[0].text

    def encode(value: str) -> str:
        return quote(value, safe="").replace("-", "%2D")

    if len(text) > TEXT_FRAGMENT_MAX_LENGTH:
        directive = f"{encode(text[:TEXT_FRAGMENT_EDGE_LENGTH])},{encode(text[-TEXT_FRAGMENT_EDGE_LENGTH:])}"
    else:
        directive = encode(text)
    return Fact(
        value=answer.value,
        evidence_text="\n".join(fragment.text for fragment in selected),
        source_url=f"{urldefrag(selected[0].page_url).url}#:~:text={directive}",
    )
