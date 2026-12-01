"""ORM-модель Item — сквозной пример сущности."""

from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.const.items import ITEM_TITLE_MAX_LENGTH
from app.database.models.base import Base, TimestampMixin


class Item(TimestampMixin, Base):
    """Простая сущность-пример для всех слоёв."""

    __tablename__ = "items"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(ITEM_TITLE_MAX_LENGTH))
    description: Mapped[str] = mapped_column(Text, default="")
