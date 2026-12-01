"""Формат ответа модели извлечения."""

from pydantic import BaseModel, ConfigDict

from app.enums import CategoryMatch, RegionMatch, SupplierType


class Answer[Value](BaseModel):
    model_config = ConfigDict(extra="forbid")

    value: Value | None
    fragments: list[int]


class Verdict[Value](BaseModel):
    """Ответ-вердикт: значение обязательно, иначе пустая категория роняет весь сайт."""

    model_config = ConfigDict(extra="forbid")

    value: Value
    fragments: list[int]


class ExtractionReply(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category_match: Verdict[CategoryMatch]
    region_match: Verdict[RegionMatch]
    supplier_type: Verdict[SupplierType]
    name: Answer[str]
    offering: Answer[str]
    city: Answer[str]
    address: Answer[str]
    work_region: Answer[str]
    min_order: Answer[str]
    price: Answer[str]
    delivery: Answer[str]
    documents: Answer[str]
