import asyncio

import pytest

from app.enums import (
    CandidateOrigin,
    CategoryMatch,
    DeclarationStatus,
    LegalStatus,
    RegionMatch,
    SiteOutcome,
    SupplierType,
)
from app.schemas.collection import (
    Candidate,
    CandidatesFound,
    Declarations,
    Fact,
    LegalEntity,
    SiteContent,
    SiteProcessed,
    SupplierCard,
    SupplierFacts,
)
from app.services.collection.collector import CollectionPipeline
from app.services.collection.errors import NoCandidatesError, SiteFailedError, SourceRejectedError


class Source:
    origin = CandidateOrigin.YANDEX

    async def find(self, category: str, region: str) -> list[list[Candidate]]:
        return [
            [Candidate(url="https://example.com", domain="example.com", title="Пример", origin=CandidateOrigin.YANDEX)]
        ]


class Loader:
    async def load(self, candidate: Candidate) -> SiteContent:
        return SiteContent(
            domain=candidate.domain,
            site_url=candidate.url,
            source_url=candidate.url,
            title=candidate.title,
            fragments=[],
            phones=[],
            emails=[],
            inn=None,
        )


class Extractor:
    async def extract(self, site: SiteContent, category: str, region: str) -> SupplierFacts:
        return SupplierFacts(
            category_match=CategoryMatch.YES,
            region_match=RegionMatch.UNKNOWN,
            supplier_type=SupplierType.UNKNOWN,
            name=None,
            offering=None,
            city=None,
            address=None,
            work_region=None,
            min_order=None,
            price=None,
            delivery=None,
            documents=None,
            rejected_answers=0,
        )


class Registry:
    async def check(self, inn: str) -> LegalEntity:
        raise AssertionError("Запрос реестра без ИНН")


class NoDeclarations:
    async def check(self, inn: str, legal_name: str) -> Declarations:
        raise AssertionError("Запрос деклараций без названия юрлица")


class RejectedSource:
    origin = CandidateOrigin.YANDEX

    async def find(self, category: str, region: str) -> list[list[Candidate]]:
        raise SourceRejectedError("отказ")


class EmptySource:
    origin = CandidateOrigin.YANDEX

    async def find(self, category: str, region: str) -> list[list[Candidate]]:
        return [[]]


async def test_collect_one_rejected_source_uses_other() -> None:
    pipeline = CollectionPipeline([RejectedSource(), Source()], Loader(), Extractor(), Registry(), NoDeclarations())
    events = [event async for event in pipeline.collect("мясо", "Москва")]
    assert events[0] == CandidatesFound(total=1, unavailable_sources=[CandidateOrigin.YANDEX])
    assert len(events) == 2


async def test_collect_all_rejected_sources_raises() -> None:
    pipeline = CollectionPipeline(
        [RejectedSource(), RejectedSource()], Loader(), Extractor(), Registry(), NoDeclarations()
    )
    with pytest.raises(SourceRejectedError):
        _ = [event async for event in pipeline.collect("мясо", "Москва")]


async def test_collect_empty_source_raises_no_candidates() -> None:
    pipeline = CollectionPipeline(
        [RejectedSource(), EmptySource()], Loader(), Extractor(), Registry(), NoDeclarations()
    )
    with pytest.raises(NoCandidatesError):
        _ = [event async for event in pipeline.collect("мясо", "Москва")]


async def test_collect_supplier_emits_count_and_card() -> None:
    pipeline = CollectionPipeline([Source()], Loader(), Extractor(), Registry(), NoDeclarations())
    events = [event async for event in pipeline.collect("мясо", "Москва")]
    assert events[0] == CandidatesFound(total=1)
    assert isinstance(events[1], SiteProcessed)
    assert events[1].outcome == SiteOutcome.SUPPLIER
    assert events[1].card is not None
    assert events[1].card.name == "Пример"
    assert events[1].card.legal is None


class ManySources:
    origin = CandidateOrigin.YANDEX

    def __init__(self, count: int) -> None:
        self.count = count

    async def find(self, category: str, region: str) -> list[list[Candidate]]:
        return [
            [
                Candidate(
                    url=f"https://site{index}.example",
                    domain=f"site{index}.example",
                    title="",
                    origin=CandidateOrigin.YANDEX,
                )
                for index in range(self.count)
            ]
        ]


class SiteLoaderFake:
    def __init__(self, *, inn: str | None = None, title: str = "", failure: str = "") -> None:
        self.inn = inn
        self.title = title
        self.failure = failure

    async def load(self, candidate: Candidate) -> SiteContent:
        if self.failure == "expected":
            raise SiteFailedError("не загружен")
        if self.failure == "unexpected":
            raise ValueError("неожиданная ошибка")
        return SiteContent(
            domain=candidate.domain,
            site_url=candidate.url,
            source_url=candidate.url,
            title=self.title,
            fragments=[],
            phones=[],
            emails=[],
            inn=self.inn,
        )


class FactsFake:
    def __init__(
        self, *, match: CategoryMatch = CategoryMatch.YES, name: Fact | None = None, failure: str = ""
    ) -> None:
        self.match = match
        self.name = name
        self.failure = failure

    async def extract(self, site: SiteContent, category: str, region: str) -> SupplierFacts:
        if self.failure == "rejected":
            raise SourceRejectedError("ключ")
        if self.failure == "failed":
            raise SiteFailedError("ошибка")
        return (await Extractor().extract(site, category, region)).model_copy(
            update={"category_match": self.match, "name": self.name}
        )


class RecordingRegistry:
    def __init__(self) -> None:
        self.calls: list[str] = []

    async def check(self, inn: str) -> LegalEntity:
        self.calls.append(inn)
        return LegalEntity(inn=inn, status=LegalStatus.ACTIVE, legal_name=None, registered_on=None)


@pytest.mark.parametrize(
    ("name", "title", "expected"),
    [
        ("Факт", "Заголовок", "Факт"),
        (None, "Заголовок", "Заголовок"),
        (None, "", "site0.example"),
    ],
)
@pytest.mark.parametrize("inn", [None, "1234567890"])
async def test_collect_name_and_inn_choose_values(name: str | None, title: str, expected: str, inn: str | None) -> None:
    fact = Fact(value=name, evidence_text="текст", source_url="https://site0.example") if name else None
    registry = RecordingRegistry()
    pipeline = CollectionPipeline(
        [ManySources(1)], SiteLoaderFake(inn=inn, title=title), FactsFake(name=fact), registry, NoDeclarations()
    )
    events = [event async for event in pipeline.collect("мясо", "Москва")]
    event = events[1]
    assert isinstance(event, SiteProcessed)
    assert event.card is not None
    assert event.card.name == expected
    assert (event.card.legal is not None) == (inn is not None)
    assert registry.calls == ([inn] if inn else [])


async def test_collect_not_supplier_does_not_query_registry() -> None:
    registry = RecordingRegistry()
    pipeline = CollectionPipeline(
        [ManySources(1)],
        SiteLoaderFake(inn="1234567890"),
        FactsFake(match=CategoryMatch.NO),
        registry,
        NoDeclarations(),
    )
    events = [event async for event in pipeline.collect("мясо", "Москва")]
    assert events[1] == SiteProcessed(domain="site0.example", outcome=SiteOutcome.NOT_SUPPLIER, card=None)
    assert registry.calls == []


@pytest.mark.parametrize("failure", ["expected", "unexpected"])
async def test_collect_site_failure_emits_failed(failure: str, caplog: pytest.LogCaptureFixture) -> None:
    pipeline = CollectionPipeline(
        [ManySources(1)], SiteLoaderFake(failure=failure), FactsFake(), Registry(), NoDeclarations()
    )
    events = [event async for event in pipeline.collect("мясо", "Москва")]
    assert events[1] == SiteProcessed(domain="site0.example", outcome=SiteOutcome.FAILED, card=None)
    assert "site0.example" in caplog.text


class RejectingExtractor:
    async def extract(self, site: SiteContent, category: str, region: str) -> SupplierFacts:
        facts = await Extractor().extract(site, category, region)
        return facts.model_copy(update={"rejected_answers": 2})


async def test_collect_rejected_answers_are_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO", logger="app.services.collection.collector")
    pipeline = CollectionPipeline([Source()], Loader(), RejectingExtractor(), Registry(), NoDeclarations())
    [event async for event in pipeline.collect("мясо", "Москва")]
    assert any("example.com" in record.message and "2" in record.message for record in caplog.records)


async def test_collect_extraction_failure_emits_failed() -> None:
    pipeline = CollectionPipeline([ManySources(1)], Loader(), FactsFake(failure="failed"), Registry(), NoDeclarations())
    events = [event async for event in pipeline.collect("мясо", "Москва")]
    assert events[1] == SiteProcessed(domain="site0.example", outcome=SiteOutcome.FAILED, card=None)


class DelayedLoader:
    def __init__(self) -> None:
        self.release = asyncio.Event()

    async def load(self, candidate: Candidate) -> SiteContent:
        if candidate.domain == "site0.example":
            await self.release.wait()
        return await SiteLoaderFake().load(candidate)


async def test_collect_fast_site_emitted_before_slow_site() -> None:
    loader = DelayedLoader()
    pipeline = CollectionPipeline([ManySources(2)], loader, FactsFake(), Registry(), NoDeclarations())
    async with asyncio.timeout(5):
        events = pipeline.collect("мясо", "Москва")
        assert await anext(events) == CandidatesFound(total=2)
        event = await anext(events)
        assert isinstance(event, SiteProcessed)
        assert event.domain == "site1.example"
        loader.release.set()
        remaining = [event async for event in events]
        assert len(remaining) == 1


async def test_collect_slow_site_times_out(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.services.collection.collector.SITE_TIMEOUT_SECONDS", 0.01)
    pipeline = CollectionPipeline([ManySources(2)], DelayedLoader(), FactsFake(), Registry(), NoDeclarations())
    events = [event async for event in pipeline.collect("мясо", "Москва")]
    assert SiteProcessed(domain="site0.example", outcome=SiteOutcome.FAILED, card=None) in events
    assert any(
        isinstance(event, SiteProcessed) and event.domain == "site1.example" and event.outcome == SiteOutcome.SUPPLIER
        for event in events
    )


async def test_collect_rejected_llm_stops_queued_sites(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.services.collection.collector.SITE_CONCURRENCY", 1)
    calls: list[str] = []

    class RejectedExtractor:
        async def extract(self, site: SiteContent, category: str, region: str) -> SupplierFacts:
            calls.append(site.domain)
            raise SourceRejectedError("ключ")

    pipeline = CollectionPipeline([ManySources(3)], Loader(), RejectedExtractor(), Registry(), NoDeclarations())
    with pytest.raises(SourceRejectedError):
        _ = [event async for event in pipeline.collect("мясо", "Москва")]
    assert calls == ["site0.example"]


@pytest.mark.parametrize(
    ("inn", "expected"),
    [
        (None, None),
        ("1234567890", Declarations(status=DeclarationStatus.FOUND, active_count=1, checked_count=1, latest=[])),
    ],
)
async def test_collect_declarations_follow_legal_entity(inn: str | None, expected: Declarations | None) -> None:
    class NamedRegistry:
        async def check(self, inn: str) -> LegalEntity:
            return LegalEntity(inn=inn, status=LegalStatus.ACTIVE, legal_name="ООО «ТЕСТ»", registered_on=None)

    class DeclarationsFake:
        async def check(self, inn: str, legal_name: str) -> Declarations:
            assert inn == "1234567890"
            assert legal_name == "ООО «ТЕСТ»"
            return Declarations(status=DeclarationStatus.FOUND, active_count=1, checked_count=1, latest=[])

    pipeline = CollectionPipeline([Source()], SiteLoaderFake(inn=inn), Extractor(), NamedRegistry(), DeclarationsFake())
    events = [event async for event in pipeline.collect("мясо", "Москва")]
    event = events[1]
    assert isinstance(event, SiteProcessed)
    assert event.card is not None
    assert event.card.declarations == expected
    saved = event.card.model_dump(exclude={"declarations"})
    assert SupplierCard.model_validate(saved).declarations is None
