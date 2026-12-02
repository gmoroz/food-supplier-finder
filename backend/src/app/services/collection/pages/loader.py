import asyncio
import re
from urllib.parse import urldefrag, urljoin, urlsplit

import httpx

from app.const.pages import (
    PAGE_LINK_TERMS,
    PAGE_MAX_RESPONSE_BYTES,
    PAGE_RETRIES,
    PAGE_RETRY_DELAY_SECONDS,
    PAGE_TIMEOUT_SECONDS,
    ROLE_EMAIL_NAMES,
)
from app.const.searches import MAX_PAGES_PER_SITE
from app.const.sources import BROWSER_USER_AGENT
from app.schemas.collection import Candidate, Fragment, SiteContent
from app.services.collection.errors import SiteFailedError
from app.services.collection.pages.content import parse_page


def _valid_redirect(target: str, domain: str, redirects: int) -> bool:
    parsed = urlsplit(target)
    hostname = parsed.hostname or ""
    return (
        redirects < 5
        and parsed.scheme in {"http", "https"}
        and bool(hostname)
        and hostname.lower().removeprefix("www.") == domain.lower().removeprefix("www.")
    )


async def _read_html(response: httpx.Response) -> bytes:
    if "text/html" not in response.headers.get("content-type", "").lower():
        raise SiteFailedError("Ответ не является HTML")
    content = bytearray()
    async for chunk in response.aiter_bytes():
        content.extend(chunk)
        if len(content) > PAGE_MAX_RESPONSE_BYTES:
            raise SiteFailedError("Страница слишком велика")
    return bytes(content)


class HttpSiteLoader:
    """Загружает страницы сайта и собирает текст и контакты."""

    def __init__(self, client: httpx.AsyncClient) -> None:
        self.client = client

    async def load(self, candidate: Candidate) -> SiteContent:
        """Загружает страницы кандидата и возвращает содержимое сайта."""
        parsed = urlsplit(candidate.url)
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.hostname
            or parsed.hostname.lower().removeprefix("www.") != candidate.domain
        ):
            raise SiteFailedError("Некорректный адрес кандидата")
        site_url = f"{parsed.scheme}://{parsed.netloc}/"
        queue = list(dict.fromkeys([candidate.url, site_url]))
        visited: set[str] = set()
        fragments: list[Fragment] = []
        seen: set[str] = set()
        phones: set[str] = set()
        emails: set[str] = set()
        inn: str | None = None
        page_error: SiteFailedError | None = None
        loaded = False
        while queue and len(visited) < MAX_PAGES_PER_SITE:
            url = queue.pop(0)
            if url in visited:
                continue
            visited.add(url)
            try:
                html, url = await self._fetch(url)
            except SiteFailedError as error:
                page_error = error
                continue
            loaded = True
            page_inn, links = await asyncio.to_thread(parse_page, html, url, seen, fragments, phones, emails)
            inn = inn or page_inn
            for label, href in links:
                if not any(term in label for term in PAGE_LINK_TERMS):
                    continue
                target = urldefrag(urljoin(url, href))[0]
                target_parts = urlsplit(target)
                if (
                    target_parts.scheme in {"http", "https"}
                    and target_parts.hostname
                    and target_parts.hostname.lower().removeprefix("www.") == candidate.domain
                    and target not in visited
                    and target not in queue
                ):
                    queue.append(target)
        if not loaded and page_error is not None:
            raise page_error
        if not fragments:
            raise SiteFailedError("На сайте нет читаемого текста")
        return SiteContent(
            domain=candidate.domain,
            site_url=site_url,
            source_url=candidate.url,
            title=candidate.title,
            fragments=fragments,
            phones=sorted(phones),
            emails=sorted(
                emails,
                key=lambda address: (re.split("[^a-z]", address, maxsplit=1)[0] not in ROLE_EMAIL_NAMES, address),
            ),
            inn=inn,
        )

    async def _fetch(self, url: str) -> tuple[bytes, str]:
        domain = urlsplit(url).hostname or ""
        redirects = 0
        while True:
            for attempt in range(PAGE_RETRIES):
                try:
                    async with self.client.stream(
                        "GET",
                        url,
                        timeout=PAGE_TIMEOUT_SECONDS,
                        follow_redirects=False,
                        headers={"User-Agent": BROWSER_USER_AGENT},
                    ) as response:
                        if response.status_code in {301, 302, 303, 307, 308}:
                            target = urljoin(url, response.headers.get("location", ""))
                            if not _valid_redirect(target, domain, redirects):
                                raise SiteFailedError("Недопустимое перенаправление сайта")
                            url = target
                            redirects += 1
                            break
                        if 400 <= response.status_code < 500 and response.status_code not in {408, 429}:
                            raise SiteFailedError(f"Страница недоступна: HTTP {response.status_code}")
                        response.raise_for_status()
                        return await _read_html(response), url
                except UnicodeEncodeError as error:
                    # httpx кодирует заголовки в ASCII: кириллическая cookie сайта ломает следующий запрос.
                    raise SiteFailedError("Сайт выставил cookie, которую нельзя отправить") from error
                except (httpx.TransportError, httpx.HTTPStatusError) as error:
                    if attempt == PAGE_RETRIES - 1:
                        raise SiteFailedError("Не удалось загрузить сайт") from error
                    await asyncio.sleep(PAGE_RETRY_DELAY_SECONDS * 2**attempt)
