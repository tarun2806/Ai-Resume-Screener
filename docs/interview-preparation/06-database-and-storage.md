# 06 — Database & Storage

## Tables (verified in `app/db.py`)

```mermaid
erDiagram
    USERS ||--o| USER_PROFILES : has
    USERS ||--o{ USER_RESUMES : owns
    USERS ||--o{ USER_ANALYSES : owns
    USERS ||--o{ USER_RESUME_DOCUMENTS : owns
    USERS ||--o{ AUTH_TOKENS : has
    USERS ||--o{ AUDIT_EVENTS : actor
    USER_RESUMES ||--o{ USER_ANALYSES : referenced_by
    USER_RESUMES ||--o{ USER_RESUME_DOCUMENTS : source
    USER_ANALYSES ||--o{ USER_RESUME_DOCUMENTS : source_analysis
```

| Table | Purpose | Key columns |
|---|---|---|
| `users` | accounts | `email` unique, `password_hash`, `name`, `role` (default `applicant`), `email_verified` |
| `user_profiles` | career profile JSON | `user_id` UNIQUE FK, `data` Text(JSON) |
| `user_resumes` | uploaded resume library | `user_id` FK, `filename`, `storage_key`, `content_hash`, `size_bytes`, `parsed_document` JSON, `is_default` |
| `user_analyses` | analysis snapshots | `user_id`, `resume_id` FK, `document_id`, `job_description`, `resume_text`, `match_result` JSON, `score`, `verdict`, `scoring_version` |
| `user_resume_documents` | edited/exported versions | `user_id`, `resume_id` FK, `source_analysis_id`, `kind` (manual/ai_improved/export), `template`, `document_json`, `storage_key` |
| `auth_tokens` | single-use tokens | `user_id`, `purpose`, `token_hash` (SHA-256), `expires_at`, `used_at` |
| `audit_events` | security audit | `actor_id` FK, `actor_email`, `action`, `resource_*`, `outcome`, `request_id`, `metadata_json` (sanitized ≤2KB) |

Dropped by migration `d4e5f6a7b8c9`: jobs, applications, organizations,
memberships, invitations, processing_jobs, worker_heartbeats,
anonymous_sessions, public_screenings, public_resume_documents,
learning_consents/contributions, `audit_events.organization_id`.

## Migrations

Alembic, `backend/alembic/versions/` — 11 revisions, linear chain to head
`d4e5f6a7b8c9`. `init_db()` also `create_all`s for dev convenience, but
Alembic is source of truth. Render runs `alembic upgrade head` at boot
(`RUN_MIGRATIONS_ON_START`, single instance only). The drop migration is
destructive/irreversible — README warns to back up first.

## Why relational

Fixed schema, heavy FK relationships (user→resumes→analyses→documents),
transactional deletes, unique constraints (email, profile-per-user,
storage_key index for GC lookups). Document DB would complicate the
per-user isolation queries and cascade deletes.

## SQLite vs PostgreSQL

- **SQLite** (`backend/ai_screenx.db`, pytest in-memory): zero-config dev
  and tests; file is gitignored.
- **PostgreSQL + psycopg3** (`DATABASE_URL=postgresql+psycopg://…`): prod on
  Render/Neon — concurrent connections, managed backups.
- Code avoids dialect-specific features (`email_verified` is 0/1 int
  "SQLite-friendly bool" per `db.py:52`).

## File storage

`services/storage.py`: `StorageBackend` ABC → `LocalStorage` (dev,
`backend/data/resumes/`, gitignored) / `S3Storage` (prod, boto3, private
bucket, `S3_*`/`AWS_*` env). Keys: opaque `user/{id}/…` via `generate_key`;
`validate_key` rejects traversal. `content_hash` on `user_resumes` enables
dedup. `delete_with_retry` (3 attempts, backoff) for resilient deletes.
Orphan GC via `storage_gc.py` + `retention.py`.

## Access control & retention

- Every query filters `user_id`; cross-user resource → 404 (not 403 —
  avoids ID enumeration).
- Downloads are authenticated endpoints — no public URLs, ever.
- Account deletion removes rows + storage objects; provider backups are a
  separate retention window (documented honestly in README).
- `audit_events` retained for forensics; metadata sanitized (no resume
  content, secrets stripped, ~2KB cap).
