"""anonymous sessions + public screenings

Revision ID: b7c8d9e0f1a2
Revises: a8b9c0d1e2f3
Create Date: 2026-12-06
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'b7c8d9e0f1a2'
down_revision: Union[str, Sequence[str], None] = 'a8b9c0d1e2f3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'anonymous_sessions',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('token_hash', sa.String(length=64), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('expires_at', sa.DateTime(), nullable=False),
        sa.Column('last_activity_at', sa.DateTime(), nullable=True),
        sa.Column('revoked_at', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('token_hash'),
    )
    op.create_index('ix_anonymous_sessions_id', 'anonymous_sessions', ['id'])
    op.create_index('ix_anonymous_sessions_token_hash', 'anonymous_sessions', ['token_hash'])
    op.create_index('ix_anonymous_sessions_expires_at', 'anonymous_sessions', ['expires_at'])

    op.create_table(
        'public_screenings',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('session_id', sa.Integer(), nullable=False),
        sa.Column('resume_filename', sa.String(length=255), nullable=True),
        sa.Column('resume_storage_key', sa.String(length=300), nullable=True),
        sa.Column('content_hash', sa.String(length=64), nullable=True),
        sa.Column('job_description', sa.Text(), nullable=True),
        sa.Column('resume_text', sa.Text(), nullable=True),
        sa.Column('parsed_profile', sa.Text(), nullable=True),
        sa.Column('match_result', sa.Text(), nullable=True),
        sa.Column('score', sa.Float(), nullable=True),
        sa.Column('verdict', sa.String(length=40), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('expires_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['session_id'], ['anonymous_sessions.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_public_screenings_id', 'public_screenings', ['id'])
    op.create_index('ix_public_screenings_session_id', 'public_screenings', ['session_id'])
    op.create_index('ix_public_screenings_resume_storage_key', 'public_screenings', ['resume_storage_key'])
    op.create_index('ix_public_screenings_content_hash', 'public_screenings', ['content_hash'])
    op.create_index('ix_public_screenings_score', 'public_screenings', ['score'])
    op.create_index('ix_public_screenings_expires_at', 'public_screenings', ['expires_at'])


def downgrade() -> None:
    op.drop_table('public_screenings')
    op.drop_table('anonymous_sessions')
