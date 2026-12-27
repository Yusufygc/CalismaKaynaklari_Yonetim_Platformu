"""pdf_annotations kind kolonu ekle

Revision ID: e4a7c9b2d105
Revises: c9f4e2b7a815
Create Date: 2026-12-27 14:30:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e4a7c9b2d105"
down_revision: str | None = "c9f4e2b7a815"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("pdf_annotations") as batch_op:
        batch_op.add_column(
            sa.Column("kind", sa.String(length=16), nullable=False, server_default="highlight")
        )


def downgrade() -> None:
    with op.batch_alter_table("pdf_annotations") as batch_op:
        batch_op.drop_column("kind")
