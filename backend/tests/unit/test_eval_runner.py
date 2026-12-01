import json
from pathlib import Path

import httpx
import pytest
from eval.runner import load_labels, prediction
from pydantic import SecretStr

from app.const.extraction import FACT_FIELDS
from app.enums import CategoryMatch, RegionMatch, SupplierType
from app.schemas.collection import Fact, Fragment, SiteContent, SupplierFacts
from app.services.collection.extraction import LlmFactExtractor

PAGE = "https://example.ru"


def make_site(*texts: str) -> SiteContent:
    return SiteContent(
        domain="example.ru",
        site_url=PAGE,
        source_url=PAGE,
        title="",
        fragments=[Fragment(id=number, text=text, page_url=PAGE) for number, text in enumerate(texts, start=1)],
        phones=[],
        emails=[],
        inn=None,
    )


def test_load_labels_missing_file_explains_how_to_proceed(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match=r"labels\.json"):
        load_labels(tmp_path / "labels.json")


def test_prediction_duplicate_fragment_text_gets_every_matching_number() -> None:
    site = make_site("Ферма", "Доставка по городу", "Ферма")
    facts = SupplierFacts.model_validate(
        {
            "category_match": CategoryMatch.YES,
            "region_match": RegionMatch.IN_REGION,
            "supplier_type": SupplierType.MANUFACTURER,
            "rejected_answers": 0,
            **dict.fromkeys(FACT_FIELDS),
            "name": Fact(value="Ферма", evidence_text="Ферма", source_url=PAGE),
            "delivery": Fact(value="по городу", evidence_text="Доставка по городу\nФерма", source_url=PAGE),
        }
    )

    predicted = prediction(site, facts).model_dump()

    assert predicted["name"] == {"value": "Ферма", "fragments": [1, 3]}
    assert predicted["delivery"] == {"value": "по городу", "fragments": [1, 2, 3]}
    assert predicted["price"] is None


async def test_prediction_from_product_extractor_keeps_confirmed_fragment_numbers() -> None:
    site = make_site("Ферма поставляет мясо", "Цены по запросу")
    payload = {
        "category_match": {"value": "yes", "fragments": [1]},
        "region_match": {"value": "unknown", "fragments": []},
        "supplier_type": {"value": "unknown", "fragments": []},
        **{field: {"value": None, "fragments": []} for field in FACT_FIELDS},
        "name": {"value": "Ферма", "fragments": [1]},
    }

    def respond(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(payload)}}]})

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        extractor = LlmFactExtractor(client, "https://llm.example/v1", SecretStr("key"), "model")
        predicted = prediction(site, await extractor.extract(site, "мясо", "Москва"))

    assert predicted.model_dump()["name"] == {"value": "Ферма", "fragments": [1]}
    assert predicted.category_match == CategoryMatch.YES
