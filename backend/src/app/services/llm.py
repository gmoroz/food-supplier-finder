"""Клиент OpenAI-совместимого API."""

import asyncio

import httpx
from pydantic import BaseModel, SecretStr, ValidationError

from app.const.extraction import LLM_ATTEMPTS, LLM_RETRY_DELAY_SECONDS, LLM_TIMEOUT_SECONDS


class LlmConfigError(Exception):
    """Отказ из-за ключа или настроек LLM."""


class LlmRequestError(Exception):
    """Отказ запроса или неверный ответ LLM."""


class Message(BaseModel):
    """Содержимое сообщения модели."""

    content: str


class Choice(BaseModel):
    """Вариант ответа модели."""

    message: Message


class Completion(BaseModel):
    """Ответ API с вариантами сообщения."""

    choices: list[Choice]


class LlmClient:
    """Клиент LLM с HTTP-сессией, адресом, ключом и именем модели."""

    def __init__(self, client: httpx.AsyncClient, base_url: str, api_key: SecretStr, model: str) -> None:
        self.client = client
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model

    async def request[T: BaseModel](
        self, prompt: str, schema: type[T], schema_name: str, *, retry_invalid: bool = False
    ) -> T:
        """Запросить ответ по промпту и схеме, повторяя временные ошибки."""
        if not self.api_key.get_secret_value().strip() or not self.model.strip():
            raise LlmConfigError("Не настроены параметры LLM")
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
                                "name": schema_name,
                                "strict": True,
                                "schema": schema.model_json_schema(),
                            },
                        },
                        "messages": [{"role": "user", "content": prompt}],
                    },
                    timeout=LLM_TIMEOUT_SECONDS,
                )
                if response.status_code in (401, 403):
                    raise LlmConfigError("LLM отклонила ключ")
                response.raise_for_status()
                completion = Completion.model_validate(response.json())
                if not completion.choices:
                    raise ValueError("LLM вернула пустой ответ")
                return schema.model_validate_json(completion.choices[0].message.content)
            except (httpx.HTTPStatusError, httpx.TimeoutException, httpx.NetworkError) as exc:
                if (
                    isinstance(exc, httpx.HTTPStatusError)
                    and exc.response.status_code != 429
                    and exc.response.status_code < 500
                ):
                    raise LlmRequestError("LLM отклонила запрос") from exc
                if attempt + 1 == LLM_ATTEMPTS:
                    raise LlmRequestError("LLM недоступна после повторов") from exc
            except (ValueError, ValidationError) as exc:
                if not retry_invalid or attempt + 1 == LLM_ATTEMPTS:
                    raise LlmRequestError("LLM вернула неверный ответ") from exc
            await asyncio.sleep(LLM_RETRY_DELAY_SECONDS * (attempt + 1))
        raise LlmRequestError("LLM недоступна")
