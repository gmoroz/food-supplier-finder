"""Хранение поисков, карточек и пользовательских отметок."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database.models.base import Base
from app.enums import CandidateOrigin


class Search(Base):
    """Состояние общего поиска."""

    __tablename__ = "searches"
    __table_args__ = (
        Index(
            "uq_searches_running_key",
            "normalized_category",
            "normalized_region",
            unique=True,
            postgresql_where=text("status = 'running'"),
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    category: Mapped[str] = mapped_column(String(120))
    region: Mapped[str] = mapped_column(String(80))
    normalized_category: Mapped[str] = mapped_column(Text)
    normalized_region: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20))
    failure_reason: Mapped[str | None] = mapped_column(String(30))
    unavailable_sources: Mapped[list[CandidateOrigin]] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sites_total: Mapped[int] = mapped_column(Integer, default=0)
    sites_processed: Mapped[int] = mapped_column(Integer, default=0)
    suppliers_found: Mapped[int] = mapped_column(Integer, default=0)
    not_suppliers: Mapped[int] = mapped_column(Integer, default=0)
    failed_sites: Mapped[int] = mapped_column(Integer, default=0)


class InquiryAttempt(Base):
    """Зафиксированная попытка создания письма КП."""

    __tablename__ = "inquiry_attempts"
    __table_args__ = (Index("ix_inquiry_attempts_created_at", "created_at"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    key_hash: Mapped[str] = mapped_column(String(64))
    domain: Mapped[str] = mapped_column(String(253))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SearchRequest(Base):
    """Последнее обращение ключа к нормализованному запросу."""

    __tablename__ = "search_requests"

    key_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    normalized_category: Mapped[str] = mapped_column(Text, primary_key=True)
    normalized_region: Mapped[str] = mapped_column(Text, primary_key=True)
    search_id: Mapped[UUID] = mapped_column(ForeignKey("searches.id", ondelete="CASCADE"))
    category: Mapped[str] = mapped_column(String(120))
    region: Mapped[str] = mapped_column(String(80))
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SearchCard(Base):
    """Карточка поставщика в результате поиска."""

    __tablename__ = "search_cards"

    search_id: Mapped[UUID] = mapped_column(ForeignKey("searches.id", ondelete="CASCADE"), primary_key=True)
    domain: Mapped[str] = mapped_column(String(253), primary_key=True)
    card: Mapped[dict[str, object]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SupplierPreference(Base):
    """Отметка и заметка владельца ключа."""

    __tablename__ = "supplier_preferences"

    key_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    domain: Mapped[str] = mapped_column(String(253), primary_key=True)
    in_shortlist: Mapped[bool] = mapped_column(default=False)
    note: Mapped[str | None] = mapped_column(Text)
