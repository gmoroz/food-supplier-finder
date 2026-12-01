import re

import phonenumbers
from bs4 import BeautifulSoup, Tag
from razdel import sentenize  # type: ignore[import-untyped]

from app.schemas.collection import Fragment

EMAIL_PATTERN = re.compile(r"[\w.+-]+@[\w.-]+\.[a-zA-Zа-яА-Я]{2,}")
INN_PATTERN = re.compile(r"ИНН\s*[:№]?\s*(\d{10}|\d{12})(?!\d)", re.IGNORECASE)
BLOCK_TAGS = ("p", "h1", "h2", "h3", "h4", "li", "tr", "div")
BLOCK_SELECTOR = ", ".join(BLOCK_TAGS)


def valid_inn(inn: str) -> bool:
    """Проверяет контрольные цифры десяти- или двенадцатизначного ИНН."""
    digits = [int(digit) for digit in inn]
    if len(digits) == 10:
        return sum(a * b for a, b in zip(digits, (2, 4, 10, 3, 5, 9, 4, 6, 8), strict=False)) % 11 % 10 == digits[9]
    if len(digits) == 12:
        first = sum(a * b for a, b in zip(digits, (7, 2, 4, 10, 3, 5, 9, 4, 6, 8), strict=False)) % 11 % 10
        second = sum(a * b for a, b in zip(digits, (3, 7, 2, 4, 10, 3, 5, 9, 4, 6, 8), strict=False)) % 11 % 10
        return first == digits[10] and second == digits[11]
    return False


def _fragment_text(tag: Tag) -> str:
    # Вложенные блоки дают свои фрагменты, поэтому у div берётся только текст вне них, включая строчную разметку.
    if tag.name != "div" or not tag.select_one(BLOCK_SELECTOR):
        return tag.get_text(" ", strip=True)
    own_text = "".join(
        child.get_text()
        for child in tag.children
        if not (isinstance(child, Tag) and (child.name in BLOCK_TAGS or child.select_one(BLOCK_SELECTOR)))
    )
    return " ".join(own_text.split())


def parse_page(
    html: bytes, url: str, seen: set[str], fragments: list[Fragment], phones: set[str], emails: set[str]
) -> tuple[str | None, list[tuple[str, str]]]:
    """Разбирает страницу, добавляет фрагменты и контакты, возвращает ИНН и ссылки."""
    soup = BeautifulSoup(html, "lxml")
    # Ссылки собираются до удаления noscript: там лежит запасное меню сайтов на JavaScript.
    links = [(link.get_text(" ", strip=True).lower(), str(link.get("href", ""))) for link in soup.select("a[href]")]
    for tag in soup(["script", "style", "noscript", "svg"]):
        tag.decompose()
    text = soup.get_text(" ", strip=True)
    emails.update(address.lower() for address in EMAIL_PATTERN.findall(text))
    for link in soup.select("a[href]"):
        href = str(link.get("href", ""))
        if href.lower().startswith("mailto:"):
            emails.update(address.lower() for address in EMAIL_PATTERN.findall(href))
        if href.lower().startswith("tel:"):
            text += " " + href[4:]
    for match in phonenumbers.PhoneNumberMatcher(text, "RU"):
        if phonenumbers.is_valid_number(match.number):
            phones.add(phonenumbers.format_number(match.number, phonenumbers.PhoneNumberFormat.E164))
    inn = next((match.group(1) for match in INN_PATTERN.finditer(text) if valid_inn(match.group(1))), None)
    for tag in soup.select(BLOCK_SELECTOR):
        value = _fragment_text(tag)
        pieces = [value] if tag.name in {"li", "tr"} else [sentence.text for sentence in sentenize(value)]
        for piece in pieces:
            if piece and piece not in seen:
                seen.add(piece)
                fragments.append(Fragment(id=len(fragments) + 1, text=piece, page_url=url))
    return inn, links
