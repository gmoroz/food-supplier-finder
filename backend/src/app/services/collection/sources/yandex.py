import asyncio
import base64
import binascii
import json
from urllib.parse import urlsplit

import httpx
from lxml import etree  # type: ignore[import-untyped]

from app.const.sources import (
    SOURCE_MAX_RESPONSE_BYTES,
    SOURCE_RETRIES,
    SOURCE_RETRY_DELAY_SECONDS,
    SOURCE_TIMEOUT_SECONDS,
    YANDEX_SEARCH_URL,
)
from app.enums import CandidateOrigin
from app.schemas.collection import Candidate
from app.services.collection.errors import SourceRejectedError, SourceUnavailableError


class YandexSource:
    """Получает результаты четырёх поисковых запросов Yandex Search API."""

    def __init__(
        self,
        client: httpx.AsyncClient,
        api_key: str,
        folder_id: str,
        *,
        retry_delay: float = SOURCE_RETRY_DELAY_SECONDS,
    ) -> None:
        self.client = client
        self.api_key = api_key
        self.folder_id = folder_id
        self.retry_delay = retry_delay

    async def find(self, category: str, region: str) -> list[Candidate]:
        """Возвращает результаты для категории и региона в порядке запросов."""
        return [candidate for group in await self.find_lists(category, region) for candidate in group]

    async def find_lists(self, category: str, region: str) -> list[list[Candidate]]:
        """Возвращает отдельный упорядоченный список для каждой формулировки."""
        if not self.api_key.strip() or not self.folder_id.strip():
            raise SourceRejectedError("Не заданы ключ или каталог Yandex")
        queries = (
            f"{category} оптом производитель {region}",
            f"{category} поставщик для ресторанов {region}",
            f"купить {category} оптом {region}",
            f"{category} оптом с доставкой {region}",
        )
        return [await self._search(query) for query in queries]

    async def _search(self, query: str) -> list[Candidate]:
        for attempt in range(SOURCE_RETRIES):
            try:
                async with self.client.stream(
                    "POST",
                    YANDEX_SEARCH_URL,
                    headers={"Authorization": f"Api-Key {self.api_key}"},
                    json={"query": {"searchType": "SEARCH_TYPE_RU", "queryText": query}, "folderId": self.folder_id},
                    timeout=SOURCE_TIMEOUT_SECONDS,
                ) as response:
                    if response.status_code in (401, 403):
                        raise SourceRejectedError("Yandex отклонил ключ доступа")
                    if response.status_code == 429 or response.status_code >= 500:
                        raise httpx.HTTPStatusError(
                            "Yandex временно недоступен", request=response.request, response=response
                        )
                    response.raise_for_status()
                    content = bytearray()
                    async for chunk in response.aiter_bytes():
                        content.extend(chunk)
                        if len(content) > SOURCE_MAX_RESPONSE_BYTES:
                            raise SourceUnavailableError("Ответ Yandex слишком велик")
                    return self._parse(bytes(content))
            except (httpx.TimeoutException, httpx.NetworkError, httpx.HTTPStatusError) as error:
                if attempt == SOURCE_RETRIES - 1:
                    raise SourceUnavailableError("Запрос к Yandex не выполнен") from error
                await asyncio.sleep(self.retry_delay * 2**attempt)
        raise SourceUnavailableError("Запрос к Yandex не выполнен")

    @staticmethod
    def _parse(content: bytes) -> list[Candidate]:
        try:
            encoded = json.loads(content)["rawData"]
            parser = etree.XMLParser(resolve_entities=False, no_network=True)
            xml = etree.fromstring(base64.b64decode(encoded, validate=True), parser=parser)
        except (ValueError, KeyError, TypeError, binascii.Error, etree.XMLSyntaxError) as error:
            raise SourceUnavailableError("Некорректный ответ Yandex") from error
        candidates: list[Candidate] = []
        for document in xml.findall(".//group/doc"):
            url = document.findtext("url") or ""
            parsed = urlsplit(url)
            if parsed.scheme not in {"http", "https"} or not parsed.hostname:
                continue
            title_node = document.find("title")
            title = "" if title_node is None else "".join(title_node.itertext())
            candidates.append(
                Candidate(
                    url=url,
                    domain=parsed.hostname.lower().removeprefix("www."),
                    title=title,
                    origin=CandidateOrigin.YANDEX,
                )
            )
        return candidates
