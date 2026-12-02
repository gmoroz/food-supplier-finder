import json
from pathlib import Path

import eval.runner as runner
import httpx
import pytest
from eval.labels import SiteLabel
from eval.runner import load_labels, prediction
from pydantic import SecretStr

from app.const.extraction import FACT_FIELDS
from app.enums import CategoryMatch, RegionMatch, SupplierType
from app.schemas.collection import Fact, Fragment, SiteContent, SupplierFacts
from app.services.collection.extraction import LlmFactExtractor
from app.services.llm import LlmClient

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


async def test_run_selected_domains_only_processes_requested_domains(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    labels = load_labels(runner.ROOT / "labels.json")
    (tmp_path / "labels.json").write_text(labels.model_dump_json())
    (tmp_path / "split.json").write_text(json.dumps({"dev": ["alatay.ru", "myasodom.ru"]}))
    processed: list[str] = []

    async def process(domain: str, repeat_dir: Path, semaphore: object) -> tuple[str, SiteContent, SiteLabel]:
        processed.append(domain)
        return domain, make_site("текст"), labels.root[domain]

    monkeypatch.setattr(runner, "ROOT", tmp_path)
    monkeypatch.setattr(runner, "process", process)

    await runner.run("dev", 2, ["myasodom.ru"])

    assert processed == ["myasodom.ru", "myasodom.ru"]


async def test_run_domain_outside_split_reports_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    labels = load_labels(runner.ROOT / "labels.json")
    (tmp_path / "labels.json").write_text(labels.model_dump_json())
    (tmp_path / "split.json").write_text(json.dumps({"dev": ["alatay.ru"]}))
    monkeypatch.setattr(runner, "ROOT", tmp_path)

    with pytest.raises(SystemExit, match=r"myasodom\.ru"):
        await runner.run("dev", 1, ["myasodom.ru"])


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
        "delivery_to_region": {"value": "unknown", "fragments": []},
        "supplier_type": {"value": "unknown", "fragments": []},
        **{field: {"value": None, "fragments": []} for field in FACT_FIELDS},
        "name": {"value": "Ферма", "fragments": [1]},
    }

    def respond(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(payload)}}]})

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        extractor = LlmFactExtractor(LlmClient(client, "https://llm.example/v1", SecretStr("key"), "model"))
        predicted = prediction(site, await extractor.extract(site, "мясо", "Москва"))

    assert predicted.model_dump()["name"] == {"value": "Ферма", "fragments": [1]}
    assert predicted.category_match == CategoryMatch.YES
