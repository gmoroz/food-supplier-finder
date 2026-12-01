import asyncio
from urllib.parse import urljoin, urlsplit

import httpx
from bs4 import BeautifulSoup

from app.const.searches import MAX_CANDIDATES
from app.const.sources import (
    BROWSER_USER_AGENT,
    PRODUCTCENTER_URL,
    SOURCE_MAX_RESPONSE_BYTES,
    SOURCE_RETRIES,
    SOURCE_RETRY_DELAY_SECONDS,
    SOURCE_TIMEOUT_SECONDS,
)
from app.enums import CandidateOrigin
from app.schemas.collection import Candidate
from app.services.collection.errors import SourceUnavailableError


def _producer_cards(soup: BeautifulSoup) -> dict[str, str]:
    cards: dict[str, str] = {}
    for item in soup.select(".card_item"):
        # В карточке товара ссылка на производителя несёт номер товара; номер производителя есть только
        # у кнопки прайс-листа.
        button = item.select_one("[data-producer-id]")
        for link in item.select('a[href^="/producers/"]'):
            parts = str(link.get("href", "")).split("/")
            if len(parts) < 4 or not parts[2].isdigit():
                continue
            producer_id = str(button.get("data-producer-id", "")) if button else parts[2]
            if producer_id.isdigit():
                card_url = urljoin(PRODUCTCENTER_URL, f"/producers/{producer_id}/{parts[3]}")
                cards.setdefault(card_url, link.get_text(" ", strip=True))
    return cards


def _parse_search_page(html: bytes) -> dict[str, str]:
    return _producer_cards(BeautifulSoup(html, "lxml"))


def _parse_producer_card(html: bytes, title: str) -> Candidate | None:
    card = BeautifulSoup(html, "lxml")
    site_link = card.select_one("a#producer_link")
    if site_link is None:
        return None
    address = site_link.get_text(" ", strip=True)
    if not address.startswith(("http://", "https://")):
        address = f"https://{address}"
    parsed = urlsplit(address)
    if not parsed.hostname or parsed.scheme not in {"http", "https"}:
        return None
    domain = parsed.hostname.lower().removeprefix("www.")
    if domain == "productcenter.ru" or domain.endswith(".productcenter.ru"):
        return None
    heading = card.select_one("h1")
    name = heading.get_text(" ", strip=True) if heading else title
    return Candidate(url=address, domain=domain, title=name, origin=CandidateOrigin.PRODUCTCENTER)


class ProductCenterSource:
    """Получает сайты производителей из каталога ProductCenter."""

    origin = CandidateOrigin.PRODUCTCENTER

    def __init__(self, client: httpx.AsyncClient) -> None:
        self.client = client

    async def find(self, category: str, region: str) -> list[list[Candidate]]:
        """Ищет категорию в регионе и возвращает один упорядоченный список сайтов производителей."""
        # Поиск ProductCenter не приравнивает «ё» к «е»: «охлаждённая» не находит ни одного производителя.
        query = f"{category} {region}".replace("ё", "е").replace("Ё", "Е")
        html = await self._fetch(f"{PRODUCTCENTER_URL}/search/", params={"q": query})
        producer_cards = await asyncio.to_thread(_parse_search_page, html)
        candidates: list[Candidate] = []
        for card_url, title in producer_cards.items():
            try:
                card_html = await self._fetch(card_url)
            except SourceUnavailableError:
                continue
            candidate = await asyncio.to_thread(_parse_producer_card, card_html, title)
            if candidate is not None:
                candidates.append(candidate)
            if len(candidates) >= MAX_CANDIDATES:
                break
        return [candidates]

    async def _fetch(self, url: str, *, params: dict[str, str] | None = None) -> bytes:
        for attempt in range(SOURCE_RETRIES):
            try:
                async with self.client.stream(
                    "GET",
                    url,
                    params=params,
                    timeout=SOURCE_TIMEOUT_SECONDS,
                    follow_redirects=False,
                    headers={"User-Agent": BROWSER_USER_AGENT},
                ) as response:
                    response.raise_for_status()
                    content = bytearray()
                    async for chunk in response.aiter_bytes():
                        content.extend(chunk)
                        if len(content) > SOURCE_MAX_RESPONSE_BYTES:
                            raise SourceUnavailableError("Ответ ProductCenter слишком велик")
                    return bytes(content)
            except (httpx.TimeoutException, httpx.NetworkError, httpx.HTTPStatusError) as error:
                if (
                    isinstance(error, httpx.HTTPStatusError)
                    and error.response.status_code not in {408, 429}
                    and error.response.status_code < 500
                ):
                    raise SourceUnavailableError("Страница ProductCenter недоступна") from error
                if attempt == SOURCE_RETRIES - 1:
                    raise SourceUnavailableError("ProductCenter недоступен") from error
                await asyncio.sleep(SOURCE_RETRY_DELAY_SECONDS * 2**attempt)
        raise SourceUnavailableError("ProductCenter недоступен")
