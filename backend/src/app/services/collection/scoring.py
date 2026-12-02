"""Детерминированный рейтинг поставщика."""

from app.const.scoring import (
    CONTACTS_DENOMINATOR,
    REGION_DENOMINATOR,
    REGION_SHARES,
    RELEVANCE_DENOMINATOR,
    RELEVANCE_SHARES,
    SCORE_WEIGHTS,
    TERMS_DENOMINATOR,
)
from app.enums import LegalStatus, RegionMatch
from app.schemas.collection import LegalEntity, Score, SiteContent, SupplierFacts


def score_supplier(site: SiteContent, facts: SupplierFacts, legal: LegalEntity | None) -> Score:
    """Вычислить компоненты и объяснение рейтинга по сайту, фактам и записи реестра."""
    relevance = SCORE_WEIGHTS["relevance"] * RELEVANCE_SHARES[facts.category_match] // RELEVANCE_DENOMINATOR
    region = SCORE_WEIGHTS["region"] * REGION_SHARES[facts.region_match] // REGION_DENOMINATOR
    contacts = SCORE_WEIGHTS["contacts"] * (bool(site.phones) + bool(site.emails)) // CONTACTS_DENOMINATOR
    terms = (
        SCORE_WEIGHTS["terms"]
        * sum(value is not None for value in (facts.min_order, facts.price, facts.delivery))
        // TERMS_DENOMINATOR
    )
    legal_score = SCORE_WEIGHTS["legal"] if legal and legal.status == LegalStatus.ACTIVE else 0
    documents = SCORE_WEIGHTS["documents"] if facts.documents else 0
    explanation: list[str] = []
    if facts.region_match == RegionMatch.IN_REGION:
        explanation.append("в вашем регионе")
    elif facts.region_match == RegionMatch.DELIVERS:
        explanation.append("доставляет в ваш регион")
    if facts.price and facts.min_order:
        explanation.append("есть цена и минимальный заказ")
    elif facts.price:
        explanation.append("есть цена")
    elif facts.min_order:
        explanation.append("есть минимальный заказ")
    if legal_score and legal:
        explanation.append(
            f"юрлицо действует с {legal.registered_on.year} года" if legal.registered_on else "юрлицо действует"
        )
    why = ", ".join(explanation) or "нет подтверждённых преимуществ"
    return Score(
        relevance=relevance,
        region=region,
        contacts=contacts,
        terms=terms,
        legal=legal_score,
        documents=documents,
        total=relevance + region + contacts + terms + legal_score + documents,
        why=why[0].upper() + why[1:],
    )
