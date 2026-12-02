import json
from unittest.mock import AsyncMock
from urllib.parse import quote

import httpx
import pytest
from pydantic import SecretStr, ValidationError

from app.enums import CategoryMatch, RegionMatch, SupplierType
from app.schemas.collection import Fragment, SiteContent
from app.services.collection.errors import SiteFailedError, SourceRejectedError
from app.services.collection.extraction import LlmFactExtractor
from app.services.collection.extraction.evidence import check_answer, fact_from_answer
from app.services.collection.extraction.models import Answer, ExtractionReply
from app.services.collection.extraction.prompt import EXTRACTION_RULES
from app.services.llm import LlmClient, LlmConfigError, LlmRequestError


def site() -> SiteContent:
    return SiteContent(
        domain="example.com",
        site_url="https://example.com",
        source_url="https://example.com/catalog",
        title="Пример",
        fragments=[Fragment(id=1, text="Мясо оптом от 50 кг, цена 1 000 руб.", page_url="https://example.com/a")],
        phones=[],
        emails=[],
        inn=None,
    )


def answers() -> dict[str, object]:
    fields: dict[str, object] = {
        field: {"value": None, "fragments": []}
        for field in (
            "name",
            "offering",
            "city",
            "address",
            "work_region",
            "min_order",
            "price",
            "delivery",
            "documents",
        )
    }
    fields.update(
        {
            "category_match": {"value": "yes", "fragments": [1]},
            "region_match": {"value": "in_region", "fragments": [1]},
            "supplier_type": {"value": "manufacturer", "fragments": [1]},
        }
    )
    return fields


def response(payload: dict[str, object]) -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(payload)}}]})


@pytest.mark.parametrize(
    ("client_error", "pipeline_error"),
    [(LlmConfigError, SourceRejectedError), (LlmRequestError, SiteFailedError)],
)
async def test_extract_client_failure_translates_error(
    client_error: type[Exception], pipeline_error: type[Exception]
) -> None:
    client = AsyncMock(spec=LlmClient)
    client.request.side_effect = client_error("ошибка клиента")

    with pytest.raises(pipeline_error, match="ошибка клиента"):
        await LlmFactExtractor(client).extract(site(), "мясо", "Москва")


async def test_extract_valid_request_and_source() -> None:
    payload = answers()
    payload["price"] = {"value": "1 000 руб.", "fragments": [1]}
    calls: list[dict[str, object]] = []

    def respond(request: httpx.Request) -> httpx.Response:
        calls.append(json.loads(request.content))
        assert request.url.path == "/v1/chat/completions"
        assert request.headers["authorization"] == "Bearer key"
        return response(payload)

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        facts = await LlmFactExtractor(LlmClient(client, "https://llm.example/v1", SecretStr("key"), "model")).extract(
            site(), "мясо", "Москва"
        )
    assert len(calls) == 1
    assert "мясо" in json.dumps(calls[0], ensure_ascii=False)
    assert "Москва" in json.dumps(calls[0], ensure_ascii=False)
    prompt = calls[0]["messages"][0]["content"]  # type: ignore[index]
    assert prompt.startswith(EXTRACTION_RULES)
    metadata = prompt.rsplit("\n<fragments>\n", 1)[0]
    assert site().domain in metadata
    assert site().source_url in metadata
    assert site().title in metadata
    assert "<fragments>\n[1] Мясо оптом от 50 кг, цена 1 000 руб.\n</fragments>" in prompt
    assert calls[0]["response_format"] == {
        "type": "json_schema",
        "json_schema": {"name": "extraction_reply", "strict": True, "schema": ExtractionReply.model_json_schema()},
    }
    assert facts.category_match == CategoryMatch.YES
    assert facts.price is not None
    assert facts.price.evidence_text == "Мясо оптом от 50 кг, цена 1 000 руб."
    assert facts.price.source_url.startswith("https://example.com/a#:~:text=")


async def test_extract_rejects_bad_numbers_and_fragment_ids_twice() -> None:
    payload = answers()
    payload["min_order"] = {"value": "от 100 кг", "fragments": [1]}
    payload["price"] = {"value": "1000 руб.", "fragments": [999]}
    calls: list[str] = []

    def respond(request: httpx.Request) -> httpx.Response:
        calls.append(request.content.decode())
        return response(payload)

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        facts = await LlmFactExtractor(LlmClient(client, "https://llm.example/v1", SecretStr("key"), "model")).extract(
            site(), "мясо", "Москва"
        )
    assert len(calls) == 2
    retry_content = json.loads(calls[1])["messages"][0]["content"]
    assert '"value": "от 100 кг"' in retry_content
    assert "числа отсутствуют" in retry_content
    assert facts.min_order is None
    assert facts.price is None
    assert facts.rejected_answers == 4


async def test_extract_negative_classifications_without_fragments_accepted() -> None:
    payload = answers()
    payload.update(
        {
            "category_match": {"value": "no", "fragments": []},
            "region_match": {"value": "unknown", "fragments": []},
            "supplier_type": {"value": "unknown", "fragments": []},
        }
    )
    calls: list[int] = []

    def respond(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return response(payload)

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        facts = await LlmFactExtractor(LlmClient(client, "https://llm.example/v1", SecretStr("key"), "model")).extract(
            site(), "мясо", "Москва"
        )
    assert len(calls) == 1
    assert facts.category_match == CategoryMatch.NO
    assert facts.region_match == RegionMatch.UNKNOWN
    assert facts.supplier_type == SupplierType.UNKNOWN
    assert facts.rejected_answers == 0


async def test_extract_rejects_category_without_evidence() -> None:
    payload = answers()
    payload["category_match"] = {"value": "yes", "fragments": []}
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda request: response(payload))) as client:
        with pytest.raises(SiteFailedError):
            await LlmFactExtractor(LlmClient(client, "https://llm.example/v1", SecretStr("key"), "model")).extract(
                site(), "мясо", "Москва"
            )


async def test_extract_rejected_classifications_become_unknown() -> None:
    payload = answers()
    payload["region_match"] = {"value": "in_region", "fragments": []}
    payload["supplier_type"] = {"value": "manufacturer", "fragments": [44]}
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda request: response(payload))) as client:
        facts = await LlmFactExtractor(LlmClient(client, "https://llm.example/v1", SecretStr("key"), "model")).extract(
            site(), "мясо", "Москва"
        )
    assert facts.region_match == RegionMatch.UNKNOWN
    assert facts.supplier_type == SupplierType.UNKNOWN
    assert facts.rejected_answers == 4


@pytest.mark.parametrize("status", [401, 403])
async def test_extract_rejected_http_credentials(status: int) -> None:
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda request: httpx.Response(status))) as client:
        with pytest.raises(SourceRejectedError):
            await LlmFactExtractor(LlmClient(client, "https://llm.example/v1", SecretStr("key"), "model")).extract(
                site(), "мясо", "Москва"
            )


@pytest.mark.parametrize("status", [429, 500, 503, None])
async def test_extract_transient_errors_retry_then_fail(status: int | None, monkeypatch: pytest.MonkeyPatch) -> None:
    pauses: list[float] = []
    calls: list[int | None] = []

    async def sleep(seconds: float) -> None:
        pauses.append(seconds)

    def respond(request: httpx.Request) -> httpx.Response:
        calls.append(status)
        if status is None:
            raise httpx.ReadTimeout("timeout", request=request)
        return httpx.Response(status)

    monkeypatch.setattr("app.services.llm.asyncio.sleep", sleep)
    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        with pytest.raises(SiteFailedError):
            await LlmFactExtractor(LlmClient(client, "https://llm.example/v1", SecretStr("key"), "model")).extract(
                site(), "мясо", "Москва"
            )
    assert len(calls) == 3
    assert pauses == [0.5, 1.0]


@pytest.mark.parametrize(("key", "model"), [("", "model"), ("key", "")])
async def test_extract_missing_credentials_rejected(key: str, model: str) -> None:
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda request: httpx.Response(200))) as client:
        with pytest.raises(SourceRejectedError):
            await LlmFactExtractor(LlmClient(client, "https://llm.example/v1", SecretStr(key), model)).extract(
                site(), "мясо", "Москва"
            )


async def test_extract_invalid_json_is_site_failure() -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(200, text="bad"))
    async with httpx.AsyncClient(transport=transport) as client:
        with pytest.raises(SiteFailedError):
            await LlmFactExtractor(LlmClient(client, "https://llm.example/v1", SecretStr("key"), "model")).extract(
                site(), "мясо", "Москва"
            )


@pytest.mark.parametrize("verdict", ["category_match", "region_match", "supplier_type"])
def test_reply_verdict_null_rejected(verdict: str) -> None:
    payload = answers()
    payload[verdict] = {"value": None, "fragments": []}
    with pytest.raises(ValidationError):
        ExtractionReply.model_validate(payload)


def test_evidence_invariant_rejects_missing_numbers_and_ids() -> None:
    fragments = {fragment.id: fragment for fragment in site().fragments}
    assert check_answer(Answer[str](value="от 100 кг", fragments=[1]), fragments, check_numbers=True) is not None
    assert check_answer(Answer[str](value="50 кг", fragments=[99]), fragments, check_numbers=True) is not None
    assert check_answer(Answer[str](value="1000 руб", fragments=[1]), fragments, check_numbers=True) is None


def test_text_fragment_url_escapes_comma_hyphen_and_cyrillic() -> None:
    text = "Сыр, оптом-поставка"
    fragment = Fragment(id=1, text=text, page_url="https://example.com/a#old")
    fact = fact_from_answer(Answer[str](value="Сыр", fragments=[1]), {1: fragment})
    assert fact.source_url == "https://example.com/a#:~:text=" + quote(text, safe="").replace("-", "%2D")
    assert "%2C" in fact.source_url
    assert "%2D" in fact.source_url
    assert "%D0" in fact.source_url


def test_text_fragment_long_text_uses_start_and_end() -> None:
    text = "Начало " + "средина " * 30 + "конец"
    fragment = Fragment(id=1, text=text, page_url="https://example.com/a")
    fact = fact_from_answer(Answer[str](value="Начало", fragments=[1]), {1: fragment})
    assert fact.source_url == (
        "https://example.com/a#:~:text=" + quote(text[:60], safe="") + "," + quote(text[-60:], safe="")
    )


async def test_extract_rejected_answer_corrected_on_retry() -> None:
    first = answers()
    first["min_order"] = {"value": "100 кг", "fragments": [1]}
    corrected = answers()
    corrected["min_order"] = {"value": "50 кг", "fragments": [1]}
    calls: list[int] = []

    def respond(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return response(first if len(calls) == 1 else corrected)

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        facts = await LlmFactExtractor(LlmClient(client, "https://llm.example/v1", SecretStr("key"), "model")).extract(
            site(), "мясо", "Москва"
        )
    assert len(calls) == 2
    assert facts.min_order is not None
    assert facts.min_order.value == "50 кг"
    assert facts.rejected_answers == 1
