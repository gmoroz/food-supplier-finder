"""Подготовка черновика запроса коммерческого предложения."""

import json
import logging

from app.const.inquiry import INQUIRY_FIELDS
from app.database.repositories.searches import SearchRepository
from app.enums import ErrorCode
from app.schemas.collection import SupplierCard
from app.schemas.inquiry import InquiryCreate, InquiryRead
from app.services.exceptions import NotFoundError, ServiceError
from app.services.llm import LlmClient, LlmConfigError, LlmRequestError

logger = logging.getLogger(__name__)


def build_prompt(card: SupplierCard, payload: InquiryCreate) -> str:
    """Собрать инструкцию и данные карточки и запроса для модели."""
    missing = {field: description for field, description in INQUIRY_FIELDS.items() if getattr(card, field) is None}
    facts = {field: getattr(card, field).value for field in INQUIRY_FIELDS if getattr(card, field) is not None}
    return (
        "Составь на русском языке тему subject и текст body письма поставщику с просьбой прислать КП. "
        "Обратись к поставщику по названию. Укажи переданные параметры закупки. "
        "Задай отдельный вопрос по каждому отсутствующему условию из missing; известные условия не спрашивай "
        "как неизвестные. Не выдумывай факты о поставщике и закупщике. "
        "Вместо имени ресторана и подписи используй [Название ресторана] и [Подпись].\n"
        + json.dumps(
            {
                "supplier": card.name,
                "known": facts,
                "missing": missing,
                "request": payload.model_dump(exclude_none=True),
            },
            ensure_ascii=False,
        )
    )


class InquiryService:
    """Создание письма по последней карточке поставщика."""

    def __init__(self, repo: SearchRepository, llm: LlmClient) -> None:
        self.repo = repo
        self.llm = llm

    async def create(self, domain: str, payload: InquiryCreate) -> InquiryRead:
        """Вернуть черновик для домена и параметров закупки."""
        card = await self.repo.latest_card(domain)
        if card is None:
            raise NotFoundError("Поставщик не найден")
        try:
            return await self.llm.request(
                build_prompt(SupplierCard.model_validate(card.card), payload),
                InquiryRead,
                "inquiry_reply",
                retry_invalid=True,
            )
        except (LlmRequestError, LlmConfigError) as exc:
            logger.exception("Не удалось сформировать письмо поставщику")
            raise ServiceError(
                503, ErrorCode.LLM_UNAVAILABLE, "Не удалось сформировать письмо. Попробуйте позже."
            ) from exc
