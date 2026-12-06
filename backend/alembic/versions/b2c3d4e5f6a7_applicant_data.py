"""authenticated applicant data: resume library, analyses, documents

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-12-07
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'b2c3d4e5f6a7'
down_revision: Union[str, Sequence[str], None] = 'a1b2c3d4e5f6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'user_resumes',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('filename', sa.String(length=255), nullable=True),
        sa.Column('storage_key', sa.String(length=300), nullable=True),
        sa.Column('content_hash', sa.String(length=64), nullable=True),
        sa.Column('size_bytes', sa.Integer(), nullable=True),
        sa.Column('content_type', sa.String(length=120), nullable=True),
        sa.Column('is_default', sa.Integer(), nullable=True),
        sa.Column('parsed_document', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_user_resumes_id'), 'user_resumes', ['id'], unique=False)
    op.create_index(op.f('ix_user_resumes_user_id'), 'user_resumes', ['user_id'], unique=False)
    op.create_index(op.f('ix_user_resumes_storage_key'), 'user_resumes', ['storage_key'], unique=False)
    op.create_index(op.f('ix_user_resumes_content_hash'), 'user_resumes', ['content_hash'], unique=False)

    op.create_table(
        'user_analyses',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('resume_id', sa.Integer(), nullable=True),
        sa.Column('document_id', sa.Integer(), nullable=True),
        sa.Column('job_description', sa.Text(), nullable=True),
        sa.Column('resume_text', sa.Text(), nullable=True),
        sa.Column('parsed_profile', sa.Text(), nullable=True),
        sa.Column('match_result', sa.Text(), nullable=True),
        sa.Column('score', sa.Float(), nullable=True),
        sa.Column('verdict', sa.String(length=40), nullable=True),
        sa.Column('scoring_version', sa.String(length=40), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
        sa.ForeignKeyConstraint(['resume_id'], ['user_resumes.id'], ),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_user_analyses_id'), 'user_analyses', ['id'], unique=False)
    op.create_index(op.f('ix_user_analyses_user_id'), 'user_analyses', ['user_id'], unique=False)
    op.create_index(op.f('ix_user_analyses_resume_id'), 'user_analyses', ['resume_id'], unique=False)
    op.create_index(op.f('ix_user_analyses_document_id'), 'user_analyses', ['document_id'], unique=False)
    op.create_index(op.f('ix_user_analyses_score'), 'user_analyses', ['score'], unique=False)

    op.create_table(
        'user_resume_documents',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('resume_id', sa.Integer(), nullable=True),
        sa.Column('source_analysis_id', sa.Integer(), nullable=True),
        sa.Column('kind', sa.String(length=20), nullable=True),
        sa.Column('filename', sa.String(length=255), nullable=True),
        sa.Column('template', sa.String(length=40), nullable=True),
        sa.Column('document_json', sa.Text(), nullable=True),
        sa.Column('storage_key', sa.String(length=300), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
        sa.ForeignKeyConstraint(['resume_id'], ['user_resumes.id'], ),
        sa.ForeignKeyConstraint(['source_analysis_id'], ['user_analyses.id'], ),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_user_resume_documents_id'), 'user_resume_documents', ['id'], unique=False)
    op.create_index(op.f('ix_user_resume_documents_user_id'), 'user_resume_documents', ['user_id'], unique=False)
    op.create_index(op.f('ix_user_resume_documents_resume_id'), 'user_resume_documents', ['resume_id'], unique=False)
    op.create_index(op.f('ix_user_resume_documents_source_analysis_id'), 'user_resume_documents', ['source_analysis_id'], unique=False)
    op.create_index(op.f('ix_user_resume_documents_storage_key'), 'user_resume_documents', ['storage_key'], unique=False)


def downgrade() -> None:
    op.drop_table('user_resume_documents')
    op.drop_table('user_analyses')
    op.drop_table('user_resumes')
