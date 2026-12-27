"""pdf_vault_notes tablosunu kaldir

Revision ID: f6b2c8e1a904
Revises: e4a7c9b2d105
Create Date: 2026-12-27 16:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f6b2c8e1a904'
down_revision: Union[str, Sequence[str], None] = 'e4a7c9b2d105'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    if 'pdf_vault_notes' in sa.inspect(op.get_bind()).get_table_names():
        op.drop_table('pdf_vault_notes')


def downgrade() -> None:
    """Downgrade schema."""
    if 'pdf_vault_notes' in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        'pdf_vault_notes',
        sa.Column('document_id', sa.Integer(), nullable=False),
        sa.Column('citekey', sa.String(length=80), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['document_id'], ['pdf_documents.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('document_id'),
        sa.UniqueConstraint('citekey'),
    )
