import threading

import httpx
import pytest
from bs4 import BeautifulSoup

import app.services.collection.pages.content as content
from app.const.pages import PAGE_MAX_RESPONSE_BYTES, PAGE_RETRIES
from app.const.searches import MAX_PAGES_PER_SITE
from app.enums import CandidateOrigin
from app.schemas.collection import Candidate
from app.services.collection.errors import SiteFailedError
from app.services.collection.pages.loader import HttpSiteLoader


async def test_loader_loads_same_domain_pages_and_extracts_contacts() -> None:
    visited: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        visited.append(str(request.url))
        if request.url.path == "/product":
            html = '<p>Продажа мяса оптом.</p><a href="/contacts">Контакты</a><a href="https://other.ru/contacts">Контакты</a>'
        elif request.url.path == "/":
            html = '<p>Продажа мяса оптом.</p><a href="/delivery">Доставка и оплата</a>'
        else:
            html = '<p>ИНН 7707083893. Телефон +7 (495) 500-55-50.</p><a href="mailto:INFO@example.ru">Почта</a>'
        return httpx.Response(200, text=html, headers={"content-type": "text/html"})

    candidate = Candidate(
        url="https://supplier.ru/product", domain="supplier.ru", title="Поставщик", origin=CandidateOrigin.YANDEX
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        site = await HttpSiteLoader(client).load(candidate)

    assert visited == [
        "https://supplier.ru/product",
        "https://supplier.ru/",
        "https://supplier.ru/contacts",
        "https://supplier.ru/delivery",
    ]
    assert [fragment.id for fragment in site.fragments] == list(range(1, len(site.fragments) + 1))
    assert sum(fragment.text == "Продажа мяса оптом." for fragment in site.fragments) == 1
    assert site.inn == "7707083893"
    assert site.phones == ["+74955005550"]
    assert site.emails == ["info@example.ru"]


async def test_loader_role_and_personal_emails_role_emails_first() -> None:
    html = (
        "<p>Отдел продаж.</p>"
        "<p>a.gusev@supplier.ru b.petrov@supplier.ru zakaz@supplier.ru sales2@supplier.ru info@supplier.ru</p>"
    )
    candidate = Candidate(url="https://supplier.ru/", domain="supplier.ru", title="", origin=CandidateOrigin.YANDEX)
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, text=html, headers={"content-type": "text/html"})
        )
    ) as client:
        site = await HttpSiteLoader(client).load(candidate)

    assert site.emails == [
        "info@supplier.ru",
        "sales2@supplier.ru",
        "zakaz@supplier.ru",
        "a.gusev@supplier.ru",
        "b.petrov@supplier.ru",
    ]


async def test_loader_non_html_site_fails() -> None:
    candidate = Candidate(url="https://supplier.ru/", domain="supplier.ru", title="", origin=CandidateOrigin.YANDEX)
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, content=b"pdf", headers={"content-type": "application/pdf"})
        )
    ) as client:
        with pytest.raises(SiteFailedError):
            await HttpSiteLoader(client).load(candidate)


async def test_loader_many_internal_links_limits_requests() -> None:
    visited: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        visited.append(str(request.url))
        links = "".join(f'<a href="/contact{index}">Контакты</a>' for index in range(10))
        return httpx.Response(
            200, text=f"<p>Страница {request.url.path}.</p>{links}", headers={"content-type": "text/html"}
        )

    candidate = Candidate(
        url="https://supplier.ru/product", domain="supplier.ru", title="", origin=CandidateOrigin.YANDEX
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        site = await HttpSiteLoader(client).load(candidate)

    assert len(visited) == MAX_PAGES_PER_SITE
    assert all(url.startswith("https://supplier.ru/") for url in visited)
    assert len(site.fragments) == MAX_PAGES_PER_SITE


async def test_loader_internal_error_retains_other_pages() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/contacts":
            return httpx.Response(404)
        return httpx.Response(
            200, text='<p>Текст сайта.</p><a href="/contacts">Контакты</a>', headers={"content-type": "text/html"}
        )

    candidate = Candidate(url="https://supplier.ru/", domain="supplier.ru", title="", origin=CandidateOrigin.YANDEX)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        site = await HttpSiteLoader(client).load(candidate)

    assert [fragment.text for fragment in site.fragments] == ["Текст сайта."]


async def test_loader_timeout_site_fails_after_retries(monkeypatch: pytest.MonkeyPatch) -> None:
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        raise httpx.ReadTimeout("timeout", request=request)

    monkeypatch.setattr("app.services.collection.pages.loader.PAGE_RETRY_DELAY_SECONDS", 0)
    candidate = Candidate(url="https://supplier.ru/", domain="supplier.ru", title="", origin=CandidateOrigin.YANDEX)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(SiteFailedError):
            await HttpSiteLoader(client).load(candidate)
    assert attempts == PAGE_RETRIES


async def test_loader_oversized_response_site_fails() -> None:
    candidate = Candidate(url="https://supplier.ru/", domain="supplier.ru", title="", origin=CandidateOrigin.YANDEX)
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(
                200, content=b"x" * (PAGE_MAX_RESPONSE_BYTES + 1), headers={"content-type": "text/html"}
            )
        )
    ) as client:
        with pytest.raises(SiteFailedError):
            await HttpSiteLoader(client).load(candidate)


async def test_loader_empty_page_site_fails() -> None:
    candidate = Candidate(url="https://supplier.ru/", domain="supplier.ru", title="", origin=CandidateOrigin.YANDEX)
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, text="<html></html>", headers={"content-type": "text/html"})
        )
    ) as client:
        with pytest.raises(SiteFailedError):
            await HttpSiteLoader(client).load(candidate)


@pytest.mark.parametrize("location", ["https://other.ru/", "http://supplier.ru/"])
async def test_loader_invalid_redirect_is_rejected(location: str) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(302, headers={"location": location})

    candidate = Candidate(url="http://supplier.ru/", domain="supplier.ru", title="", origin=CandidateOrigin.YANDEX)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(SiteFailedError):
            await HttpSiteLoader(client).load(candidate)
    assert len(requests) <= 6
    assert all(request.url.host == "supplier.ru" for request in requests)
    assert all("Mozilla/5.0" in request.headers["user-agent"] for request in requests)


async def test_loader_redirects_to_same_domain_and_extracts_text() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if str(request.url) == "https://www.supplier.ru/home":
            return httpx.Response(200, text="<p>Оптом продукты питания.</p>", headers={"content-type": "text/html"})
        return httpx.Response(302, headers={"location": "https://www.supplier.ru/home"})

    candidate = Candidate(url="http://supplier.ru/", domain="supplier.ru", title="", origin=CandidateOrigin.YANDEX)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        site = await HttpSiteLoader(client).load(candidate)
    assert site.fragments[0].text == "Оптом продукты питания."
    assert len(requests) == 2
    assert all("Mozilla/5.0" in request.headers["user-agent"] for request in requests)


async def test_loader_all_pages_client_error_reports_status() -> None:
    candidate = Candidate(url="https://supplier.ru/", domain="supplier.ru", title="", origin=CandidateOrigin.YANDEX)
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda request: httpx.Response(402))) as client:
        with pytest.raises(SiteFailedError, match="HTTP 402"):
            await HttpSiteLoader(client).load(candidate)


async def test_loader_unreachable_site_keeps_network_cause(monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Name or service not known", request=request)

    monkeypatch.setattr("app.services.collection.pages.loader.PAGE_RETRY_DELAY_SECONDS", 0)
    candidate = Candidate(url="https://supplier.ru/", domain="supplier.ru", title="", origin=CandidateOrigin.YANDEX)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(SiteFailedError) as failure:
            await HttpSiteLoader(client).load(candidate)
    assert isinstance(failure.value.__cause__, httpx.ConnectError)


async def test_loader_dropped_connection_retries_then_site_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        raise httpx.RemoteProtocolError("Server disconnected without sending a response", request=request)

    monkeypatch.setattr("app.services.collection.pages.loader.PAGE_RETRY_DELAY_SECONDS", 0)
    candidate = Candidate(url="https://supplier.ru/", domain="supplier.ru", title="", origin=CandidateOrigin.YANDEX)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(SiteFailedError) as failure:
            await HttpSiteLoader(client).load(candidate)
    assert attempts == PAGE_RETRIES
    assert isinstance(failure.value.__cause__, httpx.RemoteProtocolError)


async def test_loader_non_ascii_cookie_keeps_loaded_pages() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            text='<p>Мясо оптом.</p><a href="/contacts">Контакты</a>',
            headers=[(b"content-type", b"text/html"), (b"set-cookie", "city=Краснодар; Path=/".encode())],
        )

    candidate = Candidate(url="https://supplier.ru/", domain="supplier.ru", title="", origin=CandidateOrigin.YANDEX)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        site = await HttpSiteLoader(client).load(candidate)

    assert [fragment.text for fragment in site.fragments] == ["Мясо оптом."]


async def test_loader_not_found_does_not_retry() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(404)

    candidate = Candidate(url="https://supplier.ru/", domain="supplier.ru", title="", origin=CandidateOrigin.YANDEX)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(SiteFailedError):
            await HttpSiteLoader(client).load(candidate)
    assert len(requests) == 1


async def test_loader_noscript_menu_link_is_followed() -> None:
    visited: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        visited.append(request.url.path)
        html = '<p>Продажа мяса оптом.</p><noscript><a href="/contacts">Контакты</a></noscript>'
        return httpx.Response(200, text=html, headers={"content-type": "text/html"})

    candidate = Candidate(url="https://supplier.ru/", domain="supplier.ru", title="", origin=CandidateOrigin.YANDEX)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        await HttpSiteLoader(client).load(candidate)

    assert visited == ["/", "/contacts"]


async def test_loader_parsing_runs_off_event_loop(monkeypatch: pytest.MonkeyPatch) -> None:
    parse_threads: list[int] = []
    event_loop_thread = threading.get_ident()
    original_soup = BeautifulSoup

    def tracked_soup(html: bytes, parser: str) -> BeautifulSoup:
        parse_threads.append(threading.get_ident())
        return original_soup(html, parser)

    monkeypatch.setattr(content, "BeautifulSoup", tracked_soup)
    candidate = Candidate(url="https://supplier.ru/", domain="supplier.ru", title="", origin=CandidateOrigin.YANDEX)
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(
                200, text="<p>Оптом продукты питания.</p>", headers={"content-type": "text/html"}
            )
        )
    ) as client:
        await HttpSiteLoader(client).load(candidate)

    assert parse_threads
    assert all(thread_id != event_loop_thread for thread_id in parse_threads)
