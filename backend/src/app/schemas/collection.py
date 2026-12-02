"""Pydantic-модели данных конвейера поставщиков."""

from datetime import date

from pydantic import BaseModel, model_validator

from app.enums import (
    CandidateOrigin,
    CategoryMatch,
    DeclarationStatus,
    LegalStatus,
    RegionMatch,
    SiteOutcome,
    SupplierType,
)


class Candidate(BaseModel):
    url: str
    domain: str
    title: str
    origin: CandidateOrigin


class Fragment(BaseModel):
    id: int
    text: str
    page_url: str


class SiteContent(BaseModel):
    domain: str
    site_url: str
    source_url: str
    title: str
    fragments: list[Fragment]
    phones: list[str]
    emails: list[str]
    inn: str | None


class Fact(BaseModel):
    value: str
    evidence_text: str
    source_url: str


class SupplierFacts(BaseModel):
    category_match: CategoryMatch
    region_match: RegionMatch
    supplier_type: SupplierType
    name: Fact | None
    offering: Fact | None
    city: Fact | None
    address: Fact | None
    work_region: Fact | None
    min_order: Fact | None
    price: Fact | None
    delivery: Fact | None
    documents: Fact | None
    rejected_answers: int


class LegalEntity(BaseModel):
    inn: str
    status: LegalStatus
    legal_name: str | None
    registered_on: date | None


class Declaration(BaseModel):
    number: str
    product: str
    valid_until: date | None
    url: str


class Declarations(BaseModel):
    status: DeclarationStatus
    active_count: int
    checked_count: int
    latest: list[Declaration]


class Score(BaseModel):
    relevance: int
    region: int
    contacts: int
    terms: int
    legal: int
    documents: int
    total: int
    why: str

    @model_validator(mode="after")
    def total_matches_components(self) -> "Score":
        """Проверить соответствие total сумме компонентов оценки."""
        component_sum = self.relevance + self.region + self.contacts + self.terms + self.legal + self.documents
        if self.total != component_sum:
            raise ValueError("total должен быть равен сумме шести компонентов оценки")
        return self


class SupplierCard(BaseModel):
    domain: str
    name: str
    site_url: str
    source_url: str
    supplier_type: SupplierType
    category_match: CategoryMatch
    region_match: RegionMatch
    offering: Fact | None
    city: Fact | None
    address: Fact | None
    work_region: Fact | None
    min_order: Fact | None
    price: Fact | None
    delivery: Fact | None
    documents: Fact | None
    phones: list[str]
    emails: list[str]
    legal: LegalEntity | None
    declarations: Declarations | None = None
    score: Score


class CandidatesFound(BaseModel):
    total: int
    unavailable_sources: list[CandidateOrigin] = []


class SiteProcessed(BaseModel):
    domain: str
    outcome: SiteOutcome
    card: SupplierCard | None


CollectionEvent = CandidatesFound | SiteProcessed
