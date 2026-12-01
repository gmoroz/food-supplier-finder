"""Добавить поиски, карточки и отметки.

Revision ID: 0002
Revises: 0001
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "searches",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("category", sa.String(120), nullable=False),
        sa.Column("region", sa.String(80), nullable=False),
        sa.Column("normalized_category", sa.Text(), nullable=False),
        sa.Column("normalized_region", sa.Text(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("failure_reason", sa.String(30)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("sites_total", sa.Integer(), nullable=False),
        sa.Column("sites_processed", sa.Integer(), nullable=False),
        sa.Column("suppliers_found", sa.Integer(), nullable=False),
        sa.Column("not_suppliers", sa.Integer(), nullable=False),
        sa.Column("failed_sites", sa.Integer(), nullable=False),
    )
    op.create_index(
        "uq_searches_running_key",
        "searches",
        ["normalized_category", "normalized_region"],
        unique=True,
        postgresql_where=sa.text("status = 'running'"),
    )
    op.create_table(
        "search_cards",
        sa.Column("search_id", sa.Uuid(), sa.ForeignKey("searches.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("domain", sa.String(253), primary_key=True),
        sa.Column("card", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "supplier_preferences",
        sa.Column("key_hash", sa.String(64), primary_key=True),
        sa.Column("domain", sa.String(253), primary_key=True),
        sa.Column("in_shortlist", sa.Boolean(), nullable=False),
        sa.Column("note", sa.Text()),
    )


def downgrade() -> None:
    op.drop_table("supplier_preferences")
    op.drop_table("search_cards")
    op.drop_index("uq_searches_running_key", table_name="searches")
    op.drop_table("searches")
