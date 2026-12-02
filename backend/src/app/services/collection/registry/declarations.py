"""Проверка деклараций в открытом реестре Росаккредитации."""

import asyncio
import base64
import binascii
import logging
import re
from datetime import UTC, date, datetime

import httpx
from pydantic import BaseModel, ValidationError

from app.const.registry import (
    FSA_ACTIVE_STATUSES,
    FSA_LATEST_LIMIT,
    FSA_PAGE_SIZE,
    FSA_PASSWORD,
    FSA_TIMEOUT_SECONDS,
    FSA_TOKEN_MARGIN_SECONDS,
    FSA_URL,
    FSA_USER_AGENT,
    FSA_USERNAME,
)
from app.enums import DeclarationStatus
from app.schemas.collection import Declaration, Declarations

logger = logging.getLogger(__name__)


class DeclarationRow(BaseModel):
    id: int
    number: str
    idStatus: int
    declEndDate: date | None
    productFullName: str
    applicantInn: str | None


class DeclarationReply(BaseModel):
    items: list[DeclarationRow]


class TokenPayload(BaseModel):
    exp: float


def search_name(legal_name: str) -> str:
    """Убрать организационно-правовую форму и кавычки из названия для поиска."""
    name = re.sub(
        r"^(?:ПУБЛИЧНОЕ АКЦИОНЕРНОЕ ОБЩЕСТВО|НЕПУБЛИЧНОЕ АКЦИОНЕРНОЕ ОБЩЕСТВО|"
        r"ОБЩЕСТВО С ОГРАНИЧЕННОЙ ОТВЕТСТВЕННОСТЬЮ|АКЦИОНЕРНОЕ ОБЩЕСТВО|"
        r"ИНДИВИДУАЛЬНЫЙ ПРЕДПРИНИМАТЕЛЬ|ООО|ПАО|АО|ИП)\s+",
        "",
        legal_name.strip(),
        flags=re.IGNORECASE,
    )
    return name.strip(' "«»')


class DeclarationsRegistry:
    """Клиент реестра деклараций с общим HTTP-клиентом и кэшем токена."""

    def __init__(self, client: httpx.AsyncClient) -> None:
        self.client = client
        self.token = ""
        self.expires_at = 0.0
        self.lock = asyncio.Lock()

    async def _token(self, rejected: str = "") -> str:
        async with self.lock:
            if self.token and self.token != rejected and self.expires_at > datetime.now(UTC).timestamp():
                return self.token
            response = await self.client.post(
                FSA_URL + "/login",
                json={"username": FSA_USERNAME, "password": FSA_PASSWORD},
                headers={"User-Agent": FSA_USER_AGENT},
                timeout=FSA_TIMEOUT_SECONDS,
            )
            response.raise_for_status()
            authorization: str = response.headers.get("authorization", "")
            scheme, separator, token = authorization.partition(" ")
            if scheme.lower() != "bearer" or not separator:
                raise ValueError("В ответе реестра отсутствует токен")
            parts = token.split(".")
            if len(parts) != 3:
                raise ValueError("Некорректный токен реестра")
            payload = parts[1] + "=" * (-len(parts[1]) % 4)
            expiry = TokenPayload.model_validate_json(base64.urlsafe_b64decode(payload)).exp
            self.token = token
            self.expires_at = expiry - FSA_TOKEN_MARGIN_SECONDS
            return token

    async def check(self, inn: str, legal_name: str) -> Declarations:
        """Найти декларации по названию и ИНН и вернуть сводку проверки."""
        failed = Declarations(status=DeclarationStatus.CHECK_FAILED, active_count=0, checked_count=0, latest=[])
        try:
            name = search_name(legal_name)
            if not name:
                raise ValueError("Пустое название заявителя")
            token = await self._token()
            for attempt in range(2):
                response = await self.client.post(
                    FSA_URL + "/api/v1/rds/common/declarations/get",
                    json={
                        "size": FSA_PAGE_SIZE,
                        "page": 0,
                        "filter": {"columnsSearch": [{"name": "applicantName", "search": name, "type": 3}]},
                        "columnsSort": [{"column": "declDate", "sort": "DESC"}],
                    },
                    headers={"Authorization": f"Bearer {token}", "User-Agent": FSA_USER_AGENT},
                    timeout=FSA_TIMEOUT_SECONDS,
                )
                if response.status_code == 401 and attempt == 0:
                    token = await self._token(rejected=token)
                    continue
                response.raise_for_status()
                rows = DeclarationReply.model_validate(response.json()).items
                matching = [row for row in rows if row.applicantInn == inn]
                active = [row for row in matching if row.idStatus in FSA_ACTIVE_STATUSES]
                return Declarations(
                    status=DeclarationStatus.FOUND if matching else DeclarationStatus.NOT_FOUND,
                    active_count=len(active),
                    checked_count=len(matching),
                    latest=[
                        Declaration(
                            number=row.number,
                            product=row.productFullName,
                            valid_until=row.declEndDate,
                            url=f"{FSA_URL}/rds/declaration/view/{row.id}",
                        )
                        for row in active[:FSA_LATEST_LIMIT]
                    ],
                )
        except (httpx.HTTPError, ValidationError, ValueError, binascii.Error, UnicodeDecodeError) as exc:
            logger.warning("Не удалось проверить декларации в Росаккредитации: %s", exc)
        return failed
