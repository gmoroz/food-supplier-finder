from datetime import date

from app.enums import CategoryMatch, LegalStatus, RegionMatch, SupplierType
from app.schemas.collection import Fact, LegalEntity, SiteContent, SupplierFacts
from app.services.collection.scoring import score_supplier


def test_score_full_supplier_matches_weights_and_explains() -> None:
    fact = Fact(value="есть", evidence_text="есть", source_url="https://example.com")
    site = SiteContent(
        domain="example.com",
        site_url="https://example.com",
        source_url="https://example.com",
        title="Поставщик",
        fragments=[],
        phones=["+79990000000"],
        emails=["mail@example.com"],
        inn=None,
    )
    facts = SupplierFacts(
        category_match=CategoryMatch.YES,
        region_match=RegionMatch.IN_REGION,
        supplier_type=SupplierType.MANUFACTURER,
        name=fact,
        offering=fact,
        city=fact,
        address=fact,
        work_region=fact,
        min_order=fact,
        price=fact,
        delivery=fact,
        documents=fact,
        rejected_answers=0,
    )
    legal = LegalEntity(
        inn="7707083893", status=LegalStatus.ACTIVE, legal_name="Компания", registered_on=date(2012, 1, 1)
    )

    score = score_supplier(site, facts, legal)

    assert (score.relevance, score.region, score.contacts, score.terms, score.legal, score.documents, score.total) == (
        30,
        25,
        15,
        15,
        10,
        5,
        100,
    )
    assert score.why == "В вашем регионе, есть цена и минимальный заказ, юрлицо действует с 2012 года"
    assert score_supplier(site, facts, legal) == score


def test_score_empty_facts_and_region_order() -> None:
    site = SiteContent(
        domain="example.com",
        site_url="https://example.com",
        source_url="https://example.com",
        title="",
        fragments=[],
        phones=[],
        emails=[],
        inn=None,
    )
    facts = SupplierFacts(
        category_match=CategoryMatch.NO,
        region_match=RegionMatch.OTHER_REGION,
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

    score = score_supplier(site, facts, None)
    in_region = score_supplier(site, facts.model_copy(update={"region_match": RegionMatch.IN_REGION}), None)

    assert score.total == 0
    assert score.why == "Нет подтверждённых преимуществ"
    assert in_region.total == 25
    assert in_region.total > score.total


def test_score_partial_components_uses_specified_shares() -> None:
    fact = Fact(value="есть", evidence_text="есть", source_url="https://example.com")
    site = SiteContent(
        domain="example.com",
        site_url="https://example.com",
        source_url="https://example.com",
        title="",
        fragments=[],
        phones=["+79990000000"],
        emails=[],
        inn=None,
    )
    facts = SupplierFacts(
        category_match=CategoryMatch.PARTIAL,
        region_match=RegionMatch.DELIVERS,
        supplier_type=SupplierType.UNKNOWN,
        name=None,
        offering=None,
        city=None,
        address=None,
        work_region=None,
        min_order=fact,
        price=None,
        delivery=None,
        documents=None,
        rejected_answers=0,
    )

    score = score_supplier(site, facts, None)

    assert (score.relevance, score.region, score.contacts, score.terms, score.total) == (15, 17, 7, 5, 44)
