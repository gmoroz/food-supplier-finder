"""Схемы черновика письма поставщику."""

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import NulFreeString


class InquiryCreate(BaseModel):
    """Параметры запроса коммерческого предложения."""

    model_config = ConfigDict(str_strip_whitespace=True)

    category: NulFreeString | None = Field(default=None, min_length=2, max_length=120)
    region: NulFreeString | None = Field(default=None, min_length=2, max_length=80)
    volume: NulFreeString | None = Field(default=None, min_length=1, max_length=120)


class InquiryRead(BaseModel):
    """Тема и текст черновика."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    subject: str = Field(min_length=1)
    body: str = Field(min_length=1)
