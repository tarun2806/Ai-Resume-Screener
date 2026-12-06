"""drop dormant recruitment/anonymous tables

Removes the schema left over from the product's earlier ATS and
anonymous-screening iterations. These tables are unreachable through any
API route; this migration destroys their rows. Approved explicitly —
run only after confirming no historical data must be retained.

Dropped: jobs, applications, organizations, organization_memberships,
organization_invitations, processing_jobs, worker_heartbeats,
anonymous_sessions, public_screenings, public_resume_documents,
learning_consents, learning_contributions — plus
audit_events.organization_id (FK to organizations).

Kept: users, user_profiles, user_resumes, user_analyses,
user_resume_documents, auth_tokens, audit_events.

Revision ID: d4e5f6a7b8c9
Revises: c3d4e5f6a7b8
Create Date: 2026-12-09
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'd4e5f6a7b8c9'
down_revision: Union[str, Sequence[str], None] = 'c3d4e5f6a7b8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_DROPPED_TABLES = [
    "learning_contributions",
    "learning_consents",
    "public_resume_documents",
    "public_screenings",
    "anonymous_sessions",
    "processing_jobs",
    "organization_invitations",
    "organization_memberships",
    "applications",
    "jobs",
    "organizations",
    "worker_heartbeats",
]


def upgrade() -> None:
    # Drop the audit_events -> organizations FK column first: batch mode
    # reflects the table, which fails once the target table is gone.
    with op.batch_alter_table("audit_events") as batch:
        batch.drop_index("ix_audit_events_organization_id")
        batch.drop_column("organization_id")
    # Child tables first so FK constraints don't block the drops.
    for table in _DROPPED_TABLES:
        op.drop_table(table)


def downgrade() -> None:
    # Destructive migration: dropped rows cannot be recovered. The
    # previous schema is preserved in earlier migrations if a rebuild
    # is ever required.
    raise NotImplementedError(
        "d4e5f6a7b8c9 is a destructive drop; restore from backup or "
        "re-run earlier migrations on a fresh database")
