"""Проверки состава запроса к модели для письма."""

import json

import httpx
import pytest
from pydantic import SecretStr

from app.const.extraction import LLM_ATTEMPTS
from app.schemas.collection import Fact
from app.schemas.inquiry import InquiryCreate, InquiryRead
from app.services.inquiry import build_prompt
from app.services.llm import LlmClient, LlmRequestError
from tests.fixtures.suppliers import supplier_card


def test_prompt_missing_fields_and_optional_request() -> None:
    card = supplier_card("one.example", 20)
    card.price = Fact(value="100 рублей", evidence_text="100 рублей", source_url="https://one.example")
    prompt = build_prompt(card, InquiryCreate(region="Москва", volume="200 кг"))
    content = json.loads(prompt.split("\n", 1)[1])
    assert set(content["missing"]) == {"min_order", "delivery", "documents", "work_region"}
    assert content["known"] == {"price": "100 рублей"}
    assert "Москва" in prompt
    assert "200 кг" in prompt


def test_prompt_omits_unspecified_request() -> None:
    card = supplier_card("one.example", 20)
    prompt = build_prompt(card, InquiryCreate())
    assert '"volume"' not in prompt
    assert '"region"' not in prompt


async def test_inquiry_llm_invalid_response_is_retried(monkeypatch: pytest.MonkeyPatch) -> None:
    attempts = 0

    def reply(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})

    monkeypatch.setattr("app.services.llm.LLM_RETRY_DELAY_SECONDS", 0)
    async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as client:
        llm = LlmClient(client, "https://llm.example", SecretStr("key"), "model")
        with pytest.raises(LlmRequestError):
            await llm.request("prompt", InquiryRead, "inquiry_reply", retry_invalid=True)
    assert attempts == LLM_ATTEMPTS
