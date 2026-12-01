"""Схемы сущности Item."""

from datetime import datetime
from typing import Annotated

from pydantic import Field, model_validator

from app.const.items import ITEM_TITLE_MAX_LENGTH
from app.schemas.common import InputSchema, OrmSchema

ItemId = Annotated[int, Field(ge=-(2**63), le=2**63 - 1)]


class ItemPagination(InputSchema):
    """Проверенные query-параметры страницы items."""

    limit: int = Field(default=20, ge=1, le=100)
    offset: int = Field(default=0, ge=0, le=2**63 - 1)


class ItemCreate(InputSchema):
    """Создание item."""

    title: str = Field(min_length=1, max_length=ITEM_TITLE_MAX_LENGTH)
    description: str = ""


class ItemPatch(InputSchema):
    """Частичное изменение item; null в поле означает «не менять»."""

    title: str | None = Field(default=None, min_length=1, max_length=ITEM_TITLE_MAX_LENGTH)
    description: str | None = None

    @model_validator(mode="before")
    @classmethod
    def _drop_null_fields(_cls: object, values: object) -> object:
        """Убрать null-поля из входа: колонки Item NOT NULL, null значит «не менять», а не запись NULL.

        :param values: сырое тело запроса.
        :return: тело без полей со значением null.
        """
        if isinstance(values, dict):
            return {field_name: value for field_name, value in values.items() if value is not None}
        return values


class ItemRead(OrmSchema):
    """Чтение item."""

    id: int
    title: str
    description: str
    created_at: datetime
    updated_at: datetime
