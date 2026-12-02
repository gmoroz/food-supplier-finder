"""Операции хранения поисков и отметок."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import func, inspect, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models.searches import InquiryAttempt, Search, SearchCard, SearchRequest, SupplierPreference
from app.enums import SearchStatus


class SearchRepository:
    """Операции над поисками в транзакции вызывающего кода."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def lock_creation(self) -> None:
        """Сериализовать проверку лимита и создание поиска."""
        await self.session.execute(select(func.pg_advisory_xact_lock(4326501)))

    async def lock_inquiry_reservation(self) -> None:
        """Сериализовать проверку дневного лимита попыток писем."""
        await self.session.execute(select(func.pg_advisory_xact_lock(4326502)))

    async def searches(self, category: str, region: str) -> list[Search]:
        """Вернуть историю нормализованного запроса."""
        statement = (
            select(Search)
            .where(Search.normalized_category == category, Search.normalized_region == region)
            .order_by(Search.created_at.desc(), Search.id.desc())
        )
        return list((await self.session.scalars(statement)).all())

    async def record_request(self, request: SearchRequest) -> None:
        """Сохранить последнее обращение к запросу."""
        statement = insert(SearchRequest).values(
            {column.key: getattr(request, column.key) for column in inspect(SearchRequest).column_attrs}
        )
        statement = statement.on_conflict_do_update(
            index_elements=[SearchRequest.key_hash, SearchRequest.normalized_category, SearchRequest.normalized_region],
            set_={
                "search_id": statement.excluded.search_id,
                "category": statement.excluded.category,
                "region": statement.excluded.region,
                "requested_at": statement.excluded.requested_at,
            },
        )
        await self.session.execute(statement)

    async def history(self, key_hash: str, limit: int) -> list[tuple[SearchRequest, Search]]:
        """Вернуть последние обращения ключа с актуальным состоянием поисков."""
        statement = (
            select(SearchRequest, Search)
            .join(Search, Search.id == SearchRequest.search_id)
            .where(SearchRequest.key_hash == key_hash)
            .order_by(SearchRequest.requested_at.desc(), SearchRequest.search_id.desc())
            .limit(limit)
        )
        return [(request, search) for request, search in (await self.session.execute(statement)).all()]

    async def count_since(self, since: datetime, until: datetime) -> int:
        """Посчитать поиски в полуоткрытом интервале since, until."""
        statement = (
            select(func.count()).select_from(Search).where(Search.created_at >= since, Search.created_at < until)
        )
        return int(await self.session.scalar(statement) or 0)

    async def count_inquiries_since(self, since: datetime, until: datetime) -> int:
        """Посчитать попытки писем в полуоткрытом интервале since, until."""
        statement = (
            select(func.count())
            .select_from(InquiryAttempt)
            .where(InquiryAttempt.created_at >= since, InquiryAttempt.created_at < until)
        )
        return int(await self.session.scalar(statement) or 0)

    async def add_inquiry_attempt(self, attempt: InquiryAttempt) -> None:
        """Добавить зарезервированную попытку создания письма."""
        self.session.add(attempt)
        await self.session.flush()

    async def count_running_since(self, updated_after: datetime) -> int:
        """Посчитать незавершённые поиски с недавним прогрессом."""
        statement = (
            select(func.count())
            .select_from(Search)
            .where(Search.status == SearchStatus.RUNNING, Search.updated_at > updated_after)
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

    async def upsert_preference(self, key_hash: str, domain: str, updates: dict[str, bool | str | None]) -> None:
        """Сохранить отметку пользователя с атомарным обновлением существующей строки."""
        insert_statement = insert(SupplierPreference).values(key_hash=key_hash, domain=domain, **updates)
        upsert = insert_statement.on_conflict_do_update(
            index_elements=[SupplierPreference.key_hash, SupplierPreference.domain],
            set_=updates,
        ).returning(SupplierPreference)
        # Отметка могла быть загружена раньше в этой сессии: RETURNING обновляет её в identity map.
        await self.session.scalars(upsert, execution_options={"populate_existing": True})
