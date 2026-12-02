"""Интерфейсы этапов конвейера поставщиков."""

from collections.abc import AsyncIterator
from typing import Protocol

from app.enums import CandidateOrigin
from app.schemas.collection import (
    Candidate,
    CollectionEvent,
    Declarations,
    LegalEntity,
    SiteContent,
    SupplierFacts,
)


class CandidateSource(Protocol):
    origin: CandidateOrigin

    async def find(self, category: str, region: str) -> list[list[Candidate]]:
        """Найти упорядоченные группы кандидатов по категории и региону."""
        ...


class SiteLoader(Protocol):
    async def load(self, candidate: Candidate) -> SiteContent:
        """Загрузить содержимое сайта кандидата."""
        ...


class FactExtractor(Protocol):
    async def extract(self, site: SiteContent, category: str, region: str) -> SupplierFacts:
        """Извлечь факты о поставщике из содержимого сайта."""
        ...


class LegalRegistry(Protocol):
    async def check(self, inn: str) -> LegalEntity:
        """Проверить юридическое лицо по ИНН."""
        ...


class DeclarationRegistry(Protocol):
    async def check(self, inn: str, legal_name: str) -> Declarations:
        """Проверить декларации организации по ИНН и названию."""
        ...


class SupplierCollector(Protocol):
    def collect(self, category: str, region: str) -> AsyncIterator[CollectionEvent]:
        """Собирать события конвейера по категории и региону."""
        ...
