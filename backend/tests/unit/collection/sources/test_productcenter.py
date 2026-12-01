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
