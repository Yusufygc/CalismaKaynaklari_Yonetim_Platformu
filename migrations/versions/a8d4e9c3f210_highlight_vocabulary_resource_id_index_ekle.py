"""highlights ve vocabulary resource_id indekslerini ekler.

Revision ID: a8d4e9c3f210
Revises: f6b2c8e1a904
Create Date: 2026-12-27 16:50:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "a8d4e9c3f210"
down_revision: Union[str, Sequence[str], None] = "f6b2c8e1a904"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_INDEXES = (
    ("ix_highlights_resource_id", "highlights", ["resource_id"]),
    ("ix_vocabulary_resource_id", "vocabulary", ["resource_id"]),
)


def _existing_indexes(inspector, table: str) -> set[str]:
    if not inspector.has_table(table):
        return set()
    return {idx["name"] for idx in inspector.get_indexes(table)}


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    for name, table, columns in _INDEXES:
        if inspector.has_table(table) and name not in _existing_indexes(inspector, table):
            op.create_index(name, table, columns)


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    for name, table, _columns in _INDEXES:
        if name in _existing_indexes(inspector, table):
            op.drop_index(name, table_name=table)
