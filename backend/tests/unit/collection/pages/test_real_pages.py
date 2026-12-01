from pathlib import Path

import httpx
import pytest

from app.enums import CandidateOrigin
from app.schemas.collection import Candidate, SiteContent
from app.services.collection.pages.loader import HttpSiteLoader


async def _load_fixture(name: str, domain: str) -> SiteContent:
    html = (Path(__file__).parents[3] / "fixtures" / "pages" / f"{name}.html").read_bytes()
    url = f"https://{domain}/"

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/":
            return httpx.Response(200, content=html, headers={"content-type": "text/html"})
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        return await HttpSiteLoader(client).load(
            Candidate(url=url, domain=domain, title=name, origin=CandidateOrigin.PRODUCTCENTER)
        )


@pytest.mark.parametrize(
    ("name", "domain", "expected"),
    [
        ("dinastia", "md-meat.ru", "Говядина"),
        ("dvor", "meat-dvor.com", "С мясом всё хорошо!"),
        ("melant", "melant-meat.ru", "Варено-копченые колбасы"),
    ],
)
async def test_real_supplier_page_produces_numbered_fragments(name: str, domain: str, expected: str) -> None:
    url = f"https://{domain}/"
    site = await _load_fixture(name, domain)

    assert expected in [fragment.text for fragment in site.fragments]
    assert len(site.fragments) > 3
    assert [fragment.id for fragment in site.fragments] == list(range(1, len(site.fragments) + 1))
    assert all(fragment.page_url == url for fragment in site.fragments)
    assert len({fragment.text for fragment in site.fragments}) == len(site.fragments)


@pytest.mark.parametrize(
    ("name", "domain", "expected"),
    [
        ("meatgraf", "meatgraf.ru", "г. Краснодар, посёлок Пригородный"),
        ("meatgraf", "meatgraf.ru", "улица Победы, 40"),
        ("ferma-atabay", "ferma-atabay.ru", "от 750 ₽‎/кг"),
        ("ferma-atabay", "ferma-atabay.ru", "от 1330 ₽‎/кг"),
        ("ferma-atabay", "ferma-atabay.ru", "от 510 ₽‎/уп."),
    ],
)
async def test_live_supplier_page_contains_visible_facts(name: str, domain: str, expected: str) -> None:
    site = await _load_fixture(f"{name}-live", domain)

    assert any(expected in fragment.text for fragment in site.fragments)
