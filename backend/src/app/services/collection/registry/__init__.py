"""Проверка организаций в ЕГРЮЛ."""

import asyncio
import logging
from datetime import UTC, datetime

import httpx
from pydantic import BaseModel, ValidationError

from app.const.registry import EGRUL_POLL_ATTEMPTS, EGRUL_POLL_DELAY_SECONDS, EGRUL_TIMEOUT_SECONDS, EGRUL_URL
from app.enums import LegalStatus
from app.schemas.collection import LegalEntity

logger = logging.getLogger(__name__)


class RegistryRow(BaseModel):
    i: str
    n: str
    r: str
    e: str | None = None


class RegistryReply(BaseModel):
    t: str | None = None
    captchaRequired: bool = False
    rows: list[RegistryRow] | None = None
    status: str | None = None


class EgrulRegistry:
    """Клиент поиска ЕГРЮЛ, использующий переданный HTTP-клиент."""

    def __init__(self, client: httpx.AsyncClient) -> None:
        self.client = client

    async def check(self, inn: str) -> LegalEntity:
        """Найти запись по ИНН и вернуть статус или отказ проверки."""
        failed = LegalEntity(inn=inn, status=LegalStatus.CHECK_FAILED, legal_name=None, registered_on=None)
        try:
            response = await self.client.post(EGRUL_URL + "/", data={"query": inn}, timeout=EGRUL_TIMEOUT_SECONDS)
            response.raise_for_status()
            reply = RegistryReply.model_validate(response.json())
            if reply.captchaRequired or not reply.t:
                return failed
            token = reply.t
            for attempt in range(EGRUL_POLL_ATTEMPTS):
                response = await self.client.get(f"{EGRUL_URL}/search-result/{token}", timeout=EGRUL_TIMEOUT_SECONDS)
                response.raise_for_status()
                reply = RegistryReply.model_validate(response.json())
                if reply.rows is not None:
                    for row in reply.rows:
                        if row.i == inn:
                            return LegalEntity(
                                inn=inn,
                                status=LegalStatus.INACTIVE if row.e else LegalStatus.ACTIVE,
                                legal_name=row.n,
                                registered_on=datetime.strptime(row.r, "%d.%m.%Y").replace(tzinfo=UTC).date(),
                            )
                    return failed
                if reply.status != "wait":
                    return failed
                if attempt + 1 < EGRUL_POLL_ATTEMPTS:
                    await asyncio.sleep(EGRUL_POLL_DELAY_SECONDS * (attempt + 1))
        except (httpx.HTTPError, ValidationError, ValueError) as exc:
            logger.warning("Не удалось проверить ИНН в ЕГРЮЛ: %s", exc)
        return failed
