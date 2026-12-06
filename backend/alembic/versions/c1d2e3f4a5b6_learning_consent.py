"""learning consents + contributions

Revision ID: c1d2e3f4a5b6
Revises: b7c8d9e0f1a2
Create Date: 2026-12-06
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c1d2e3f4a5b6'
down_revision: Union[str, Sequence[str], None] = 'b7c8d9e0f1a2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'learning_consents',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('session_id', sa.Integer(), nullable=False),
        sa.Column('purpose', sa.String(length=40), nullable=False),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('consent_version', sa.String(length=20), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('withdrawn_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['session_id'], ['anonymous_sessions.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_learning_consents_id', 'learning_consents', ['id'])
    op.create_index('ix_learning_consents_session_id', 'learning_consents', ['session_id'])

    op.create_table(
        'learning_contributions',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('session_id', sa.Integer(), nullable=False),
        sa.Column('screening_id', sa.Integer(), nullable=False),
        sa.Column('consent_id', sa.Integer(), nullable=True),
        sa.Column('purposes', sa.Text(), nullable=True),
        sa.Column('features', sa.Text(), nullable=True),
        sa.Column('dataset_version', sa.String(length=40), nullable=True),
        sa.Column('status', sa.String(length=20), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['session_id'], ['anonymous_sessions.id']),
        sa.ForeignKeyConstraint(['screening_id'], ['public_screenings.id']),
        sa.ForeignKeyConstraint(['consent_id'], ['learning_consents.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_learning_contributions_id', 'learning_contributions', ['id'])
    op.create_index('ix_learning_contributions_session_id', 'learning_contributions', ['session_id'])
    op.create_index('ix_learning_contributions_screening_id', 'learning_contributions', ['screening_id'])
    op.create_index('ix_learning_contributions_consent_id', 'learning_contributions', ['consent_id'])
    op.create_index('ix_learning_contributions_status', 'learning_contributions', ['status'])


def downgrade() -> None:
    op.drop_table('learning_contributions')
    op.drop_table('learning_consents')
