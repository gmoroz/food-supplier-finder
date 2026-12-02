"""Сохранить последние обращения ключей к поискам.

Revision ID: 0004
Revises: 0003
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "search_requests",
        sa.Column("key_hash", sa.String(64), primary_key=True),
        sa.Column("normalized_category", sa.Text(), primary_key=True),
        sa.Column("normalized_region", sa.Text(), primary_key=True),
        sa.Column("search_id", sa.Uuid(), sa.ForeignKey("searches.id", ondelete="CASCADE"), nullable=False),
        sa.Column("category", sa.String(120), nullable=False),
        sa.Column("region", sa.String(80), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("search_requests")
