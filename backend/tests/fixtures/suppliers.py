"""Фабрика карточек поставщиков для тестов."""

from app.enums import CategoryMatch, RegionMatch, SupplierType
from app.schemas.collection import Score, SupplierCard


def supplier_card(domain: str, score: int) -> SupplierCard:
    """Вернуть карточку с доменом и оценкой."""
    return SupplierCard(
        domain=domain,
        name=domain,
        site_url=f"https://{domain}",
        source_url=f"https://{domain}",
        supplier_type=SupplierType.MANUFACTURER,
        category_match=CategoryMatch.YES,
        region_match=RegionMatch.IN_REGION,
        offering=None,
        city=None,
        address=None,
        work_region=None,
        min_order=None,
        price=None,
        delivery=None,
        documents=None,
        phones=[],
        emails=[],
        legal=None,
        score=Score(relevance=score, region=0, contacts=0, terms=0, legal=0, documents=0, total=score, why=""),
    )
