"""Сбор карточек поставщиков из результатов независимых этапов."""

import asyncio
import logging
from collections.abc import AsyncIterator

from app.const.searches import SITE_CONCURRENCY, SITE_TIMEOUT_SECONDS
from app.enums import CandidateOrigin, CategoryMatch, SiteOutcome
from app.schemas.collection import Candidate, CandidatesFound, CollectionEvent, SiteProcessed, SupplierCard
from app.services.collection.errors import (
    NoCandidatesError,
    SiteFailedError,
    SourceRejectedError,
    SourceUnavailableError,
)
from app.services.collection.protocols import (
    CandidateSource,
    DeclarationRegistry,
    FactExtractor,
    LegalRegistry,
    SiteLoader,
)
from app.services.collection.scoring import score_supplier
from app.services.collection.sources.selection import select_candidates

logger = logging.getLogger(__name__)


class CollectionPipeline:
    """Оркестрировать источники и обработку сайтов."""

    def __init__(
        self,
        sources: list[CandidateSource],
        loader: SiteLoader,
        extractor: FactExtractor,
        registry: LegalRegistry,
        declarations_registry: DeclarationRegistry,
    ) -> None:
        self.sources = sources
        self.loader = loader
        self.extractor = extractor
        self.registry = registry
        self.declarations_registry = declarations_registry

    async def collect(self, category: str, region: str) -> AsyncIterator[CollectionEvent]:
        """Вернуть число кандидатов и события по мере обработки сайтов."""
        selected, unavailable_sources, rejected = await self._candidates(category, region)
        yield CandidatesFound(total=len(selected), unavailable_sources=unavailable_sources)
        if not selected:
            if rejected == len(self.sources):
                raise SourceRejectedError("Все источники отклонили запрос")
            raise NoCandidatesError("Кандидаты не найдены")
        remaining = iter(selected)
        pending: set[asyncio.Task[SiteProcessed]] = set()
        try:
            for _ in range(min(SITE_CONCURRENCY, len(selected))):
                pending.add(asyncio.create_task(self._site(next(remaining), category, region)))
            while pending:
                completed, pending = await asyncio.wait(pending, return_when=asyncio.FIRST_COMPLETED)
                events = await asyncio.gather(*completed)
                for event in events:
                    yield event
                    candidate = next(remaining, None)
                    if candidate is not None:
                        pending.add(asyncio.create_task(self._site(candidate, category, region)))
        finally:
            for task in pending:
                task.cancel()
            await asyncio.gather(*pending, return_exceptions=True)

    async def _candidates(self, category: str, region: str) -> tuple[list[Candidate], list[CandidateOrigin], int]:
        replies = await asyncio.gather(
            *(source.find(category, region) for source in self.sources), return_exceptions=True
        )
        groups: list[list[Candidate]] = []
        rejected = 0
        unavailable_sources: list[CandidateOrigin] = []
        for source, reply in zip(self.sources, replies, strict=True):
            if isinstance(reply, SourceRejectedError):
                logger.warning("Источник кандидатов отклонил запрос: %s", reply)
                rejected += 1
                unavailable_sources.append(source.origin)
            elif isinstance(reply, SourceUnavailableError):
                logger.warning("Источник кандидатов недоступен: %s", reply)
                unavailable_sources.append(source.origin)
            elif isinstance(reply, BaseException):
                raise reply
            else:
                groups.extend(reply)
        return select_candidates(groups), unavailable_sources, rejected

    async def _site(self, candidate: Candidate, category: str, region: str) -> SiteProcessed:
        try:
            async with asyncio.timeout(SITE_TIMEOUT_SECONDS):
                site = await self.loader.load(candidate)
                facts = await self.extractor.extract(site, category, region)
                if facts.rejected_answers:
                    logger.info(
                        "Сайт %s: проверка фрагментов отбросила %s ответов модели",
                        candidate.domain,
                        facts.rejected_answers,
                    )
                if facts.category_match == CategoryMatch.NO:
                    logger.info("Сайт %s не поставляет категорию «%s»", candidate.domain, category)
                    return SiteProcessed(domain=candidate.domain, outcome=SiteOutcome.NOT_SUPPLIER, card=None)
                legal = await self.registry.check(site.inn) if site.inn else None
                declarations = (
                    await self.declarations_registry.check(site.inn, legal.legal_name)
                    if site.inn and legal and legal.legal_name
                    else None
                )
                card = SupplierCard(
                    **facts.model_dump(exclude={"name", "rejected_answers"}),
                    domain=site.domain,
                    name=facts.name.value if facts.name else site.title or site.domain,
                    site_url=site.site_url,
                    source_url=site.source_url,
                    phones=site.phones,
                    emails=site.emails,
                    legal=legal,
                    declarations=declarations,
                    score=score_supplier(site, facts, legal),
                )
                return SiteProcessed(domain=candidate.domain, outcome=SiteOutcome.SUPPLIER, card=card)
        except SourceRejectedError:
            raise
        except SiteFailedError as error:
            cause = f" ({error.__cause__!r})" if error.__cause__ else ""
            logger.warning("Сайт %s не обработан: %s%s", candidate.domain, error, cause)
            return SiteProcessed(domain=candidate.domain, outcome=SiteOutcome.FAILED, card=None)
        except TimeoutError:
            logger.warning("Сайт %s не обработан за %s с", candidate.domain, SITE_TIMEOUT_SECONDS)
            return SiteProcessed(domain=candidate.domain, outcome=SiteOutcome.FAILED, card=None)
        except Exception:
            logger.exception("Ошибка обработки сайта %s", candidate.domain)
            return SiteProcessed(domain=candidate.domain, outcome=SiteOutcome.FAILED, card=None)
