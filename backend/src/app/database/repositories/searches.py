"""Операции хранения поисков и отметок."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models.searches import Search, SearchCard, SupplierPreference


class SearchRepository:
    """Операции над поисками в транзакции вызывающего кода."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def lock_creation(self) -> None:
        """Сериализовать проверку лимита и создание поиска."""
        await self.session.execute(select(func.pg_advisory_xact_lock(4326501)))

    async def searches(self, category: str, region: str) -> list[Search]:
        """Вернуть историю нормализованного запроса."""
        statement = (
            select(Search)
            .where(Search.normalized_category == category, Search.normalized_region == region)
            .order_by(Search.created_at.desc(), Search.id.desc())
        )
        return list((await self.session.scalars(statement)).all())

    async def count_since(self, since: datetime, until: datetime) -> int:
        """Посчитать поиски в полуоткрытом интервале since, until."""
        statement = (
            select(func.count()).select_from(Search).where(Search.created_at >= since, Search.created_at < until)
        )
        return int(await self.session.scalar(statement) or 0)

    async def get(self, search_id: UUID) -> Search | None:
        """Вернуть поиск по идентификатору."""
        return await self.session.scalar(select(Search).where(Search.id == search_id).with_for_update())

    async def add(self, search: Search) -> None:
        """Сохранить новый поиск."""
        self.session.add(search)
        await self.session.flush()

    async def save(self) -> None:
        """Записать изменения текущей транзакции."""
        await self.session.flush()

    async def cards(self, search_id: UUID) -> list[SearchCard]:
        """Вернуть карточки поиска."""
        return list((await self.session.scalars(select(SearchCard).where(SearchCard.search_id == search_id))).all())

    async def add_card(self, card: SearchCard) -> None:
        """Добавить карточку поиска."""
        self.session.add(card)
        await self.session.flush()

    async def preference(self, key_hash: str, domain: str) -> SupplierPreference | None:
        """Вернуть отметку ключа по домену."""
        return await self.session.get(SupplierPreference, (key_hash, domain))

    async def preferences(self, key_hash: str) -> list[SupplierPreference]:
        """Вернуть отметки и заметки ключа."""
        return list(
            (
                await self.session.scalars(select(SupplierPreference).where(SupplierPreference.key_hash == key_hash))
            ).all()
        )

    async def latest_card(self, domain: str) -> SearchCard | None:
        """Вернуть последнюю сохранённую карточку домена."""
        return await self.session.scalar(
            select(SearchCard)
            .where(SearchCard.domain == domain)
            .order_by(SearchCard.created_at.desc(), SearchCard.search_id.desc())
            .limit(1)
        )

    async def add_preference(self, preference: SupplierPreference) -> None:
        """Добавить пользовательскую отметку."""
        self.session.add(preference)
        await self.session.flush()
