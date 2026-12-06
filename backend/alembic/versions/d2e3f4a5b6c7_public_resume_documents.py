"""public resume documents (builder/PDF generation)

Revision ID: d2e3f4a5b6c7
Revises: c1d2e3f4a5b6
Create Date: 2026-12-06
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'd2e3f4a5b6c7'
down_revision: Union[str, Sequence[str], None] = 'c1d2e3f4a5b6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'public_resume_documents',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('session_id', sa.Integer(), nullable=False),
        sa.Column('source_screening_id', sa.Integer(), nullable=True),
        sa.Column('filename', sa.String(length=255), nullable=True),
        sa.Column('template', sa.String(length=40), nullable=True),
        sa.Column('document_json', sa.Text(), nullable=True),
        sa.Column('storage_key', sa.String(length=300), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('expires_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['session_id'], ['anonymous_sessions.id']),
        sa.ForeignKeyConstraint(['source_screening_id'], ['public_screenings.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_public_resume_documents_id', 'public_resume_documents', ['id'])
    op.create_index('ix_public_resume_documents_session_id', 'public_resume_documents', ['session_id'])
    op.create_index('ix_public_resume_documents_source_screening_id', 'public_resume_documents', ['source_screening_id'])
    op.create_index('ix_public_resume_documents_storage_key', 'public_resume_documents', ['storage_key'])
    op.create_index('ix_public_resume_documents_expires_at', 'public_resume_documents', ['expires_at'])


def downgrade() -> None:
    op.drop_table('public_resume_documents')
