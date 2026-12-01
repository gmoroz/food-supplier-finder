from pathlib import Path

import httpx

from app.enums import CandidateOrigin
from app.services.collection.sources.productcenter import ProductCenterSource


async def test_productcenter_real_search_and_card_returns_manufacturer_site() -> None:
    fixtures = Path(__file__).parents[3] / "fixtures" / "pages"
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path == "/search/":
            return httpx.Response(200, content=(fixtures / "productcenter.html").read_bytes())
        if request.url.path == "/producers/14996/proizvoditiel-polufabrikatov-pokrovskiie-produkty":
            return httpx.Response(200, content=(fixtures / "productcenter_card.html").read_bytes())
        if request.url.path == "/producers/27774/miasnoi-graf":
            return httpx.Response(200, content=(fixtures / "productcenter_no_site.html").read_bytes())
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        candidates = await ProductCenterSource(client).find("мясо", "Краснодар")

    assert any(
        candidate.domain == "pokprod.ru"
        and candidate.origin == CandidateOrigin.PRODUCTCENTER
        and candidate.title == "Производитель полуфабрикатов «Покровские Продукты»"
        for candidate in candidates
    )
    assert len(candidates) == 1
    assert any(request.url.path == "/producers/27774/miasnoi-graf" for request in requests)
    assert all("Mozilla/5.0" in request.headers["user-agent"] for request in requests)


async def test_productcenter_product_cards_request_producer_ids_only() -> None:
    fixtures = Path(__file__).parents[3] / "fixtures" / "pages"
    card_paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/search/":
            return httpx.Response(200, content=(fixtures / "productcenter.html").read_bytes())
        card_paths.append(request.url.path)
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        await ProductCenterSource(client).find("мясо", "Краснодар")

    assert sorted(card_paths) == sorted(
        [
            "/producers/12535/ptitsiefabrika-primorskaia",
            "/producers/14399/ooo-tsientr-oborudovaniia",
            "/producers/14414/proizvoditiel-polufabrikatov-lavrus",
            "/producers/14996/proizvoditiel-polufabrikatov-pokrovskiie-produkty",
            "/producers/18100/ooo-acari-ciar",
            "/producers/20491/top-vinier",
            "/producers/21866/naba-company",
            "/producers/27236/optmarkiet",
            "/producers/27774/miasnoi-graf",
            "/producers/29591/ip-khachatrian-ogannies-sokratovich",
            "/producers/296/ooo-pishchievyie-tiekhnologii",
            "/producers/34812/7-v-rst",
            "/producers/38941/dikiie-traditsii",
            "/producers/39425/gastronomia1778",
            "/producers/39630/kulinar-i-fiermier",
        ]
    )
