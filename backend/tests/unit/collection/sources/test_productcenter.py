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
        if request.url.path == "/producers/24792/miasnaia-dinastiia":
            return httpx.Response(200, content=(fixtures / "productcenter_card.html").read_bytes())
        if request.url.path == "/producers/27774/miasnoi-graf":
            return httpx.Response(200, content=(fixtures / "productcenter_no_site.html").read_bytes())
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        candidates = await ProductCenterSource(client).find("мясо", "Краснодар")

    assert any(
        candidate.domain == "md-meat.ru"
        and candidate.origin == CandidateOrigin.PRODUCTCENTER
        and candidate.title == "Мясная династия"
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
            "/producers/12512/kompaniia-miaso-sibiri",
            "/producers/24792/miasnaia-dinastiia",
            "/producers/27774/miasnoi-graf",
            "/producers/33062/ooo-mit-star",
            "/producers/33284/ooo-mielant",
            "/producers/33409/mpz-kompur",
            "/producers/34392/ooo-rusmitkonsierv-tm-rus-meat",
            "/producers/35898/ooo-atliet",
            "/producers/4737/ooo-novouralskii-miasnoi-dvor",
            "/producers/6145/vkusnotorg",
            "/producers/8825/borisogliebskii-miasokonsiervnyi-kombinat",
            "/producers/9862/miasnoi-dom-karlinskii",
        ]
    )
