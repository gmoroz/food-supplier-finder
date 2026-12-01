"""Извлечение и проверка фактов по страницам сайта."""

import asyncio
import json

import httpx
from pydantic import BaseModel, SecretStr, ValidationError

from app.const.extraction import (
    FACT_FIELDS,
    LLM_ATTEMPTS,
    LLM_RETRY_DELAY_SECONDS,
    LLM_TIMEOUT_SECONDS,
    UNCONFIRMABLE_VERDICTS,
)
from app.enums import CategoryMatch, RegionMatch, SupplierType
from app.schemas.collection import Fact, SiteContent, SupplierFacts
from app.services.collection.errors import SiteFailedError, SourceRejectedError
from app.services.collection.extraction.evidence import check_answer, fact_from_answer
from app.services.collection.extraction.models import Answer, ExtractionReply


class Message(BaseModel):
    content: str


class Choice(BaseModel):
    message: Message


class Completion(BaseModel):
    choices: list[Choice]


class LlmFactExtractor:
    """Клиент извлечения фактов через OpenAI-совместимый HTTP API."""

    def __init__(self, client: httpx.AsyncClient, base_url: str, api_key: SecretStr, model: str) -> None:
        self.client = client
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model

    async def _request(self, prompt: str) -> ExtractionReply:
        if not self.api_key.get_secret_value().strip() or not self.model.strip():
            raise SourceRejectedError("Не настроены параметры LLM")
        for attempt in range(LLM_ATTEMPTS):
            try:
                response = await self.client.post(
                    f"{self.base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {self.api_key.get_secret_value()}"},
                    json={
                        "model": self.model,
                        # Строгая схема не даёт модели вернуть, например, список вместо строки и уронить весь сайт.
                        "response_format": {
                            "type": "json_schema",
                            "json_schema": {
                                "name": "extraction_reply",
                                "strict": True,
                                "schema": ExtractionReply.model_json_schema(),
                            },
                        },
                        "messages": [{"role": "user", "content": prompt}],
                    },
                    timeout=LLM_TIMEOUT_SECONDS,
                )
                if response.status_code in (401, 403):
                    raise SourceRejectedError("LLM отклонила ключ")
                response.raise_for_status()
                completion = Completion.model_validate(response.json())
                if not completion.choices:
                    raise SiteFailedError("LLM вернула пустой ответ")
                return ExtractionReply.model_validate_json(completion.choices[0].message.content)
            except (httpx.HTTPStatusError, httpx.TimeoutException, httpx.NetworkError) as exc:
                if (
                    isinstance(exc, httpx.HTTPStatusError)
                    and exc.response.status_code != 429
                    and exc.response.status_code < 500
                ):
                    raise SiteFailedError("LLM отклонила запрос") from exc
                if attempt + 1 == LLM_ATTEMPTS:
                    raise SiteFailedError("LLM недоступна после повторов") from exc
            except (ValueError, ValidationError) as exc:
                raise SiteFailedError("LLM вернула неверный ответ") from exc
            await asyncio.sleep(LLM_RETRY_DELAY_SECONDS * (attempt + 1))
        raise SiteFailedError("LLM недоступна")

    async def extract(self, site: SiteContent, category: str, region: str) -> SupplierFacts:
        """Извлечь факты сайта по категории и региону, проверив фрагменты."""
        fragments = {fragment.id: fragment for fragment in site.fragments}
        prompt = (
            "Извлеки данные только из фрагментов сайта. Не подбирай похожее значение: если данных нет, value=null. "
            "Верни JSON с полями category_match (yes, partial, no), region_match (in_region, delivers, other_region, "
            "unknown), supplier_type (manufacturer, distributor, wholesaler, unknown), а также "
            f'{", ".join(FACT_FIELDS)}. Для каждого поля верни объект {{"value": значение или null, '
            '"fragments": [номера подтверждающих фрагментов]}. '
            "Для category_match=no, region_match=unknown и supplier_type=unknown допустим пустой список fragments; "
            "для остальных непустых значений укажи существующие номера. "
            f"Категория: {category}. Регион: {region}. Фрагменты:\n"
            + "\n".join(f"[{fragment.id}] {fragment.text}" for fragment in site.fragments)
        )
        accepted: dict[str, Answer[str]] = {}
        pending = {"category_match", "region_match", "supplier_type", *FACT_FIELDS}
        rejected_count = 0
        for _ in range(2):
            reply = await self._request(prompt)
            values = reply.model_dump(mode="json")
            rejected: dict[str, str] = {}
            for field in pending:
                answer = Answer[str].model_validate(values[field])
                if (answer.value is None and field != "category_match") or (
                    field in UNCONFIRMABLE_VERDICTS
                    and answer.value == UNCONFIRMABLE_VERDICTS[field]
                    and not answer.fragments
                ):
                    accepted[field] = answer
                    continue
                reason = check_answer(answer, fragments, check_numbers=field in FACT_FIELDS)
                if answer.value is None:
                    reason = "нет ответа о категории"
                if reason:
                    rejected[field] = reason
                else:
                    accepted[field] = answer
            rejected_count += len(rejected)
            if not rejected:
                break
            pending = set(rejected)
            corrections = {field: {"answer": values[field], "reason": reason} for field, reason in rejected.items()}
            prompt += "\nИсправь отклонённые ответы и верни полный JSON: " + json.dumps(corrections, ensure_ascii=False)
        category_answer = accepted.get("category_match")
        if category_answer is None or category_answer.value is None:
            raise SiteFailedError("Категория не подтверждена фрагментами")
        card: dict[str, Fact | None] = {}
        for field in FACT_FIELDS:
            card_answer = accepted.get(field)
            card[field] = (
                fact_from_answer(card_answer, fragments) if card_answer and card_answer.value is not None else None
            )
        region_answer = accepted.get("region_match")
        type_answer = accepted.get("supplier_type")
        return SupplierFacts(
            category_match=CategoryMatch(category_answer.value),
            region_match=(
                RegionMatch(region_answer.value) if region_answer and region_answer.value else RegionMatch.UNKNOWN
            ),
            supplier_type=(
                SupplierType(type_answer.value) if type_answer and type_answer.value else SupplierType.UNKNOWN
            ),
            rejected_answers=rejected_count,
            **card,
        )
