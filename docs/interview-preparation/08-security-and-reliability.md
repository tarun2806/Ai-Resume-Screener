# 08 — Security & Reliability

Every claim verified against code. Format: control → implementation →
threat addressed → residual risk.

## Authentication & passwords

- **PBKDF2 hashing** — `app/auth.py:23-41` (`hash_password`/`verify_password`).
  Threat: credential theft from DB dump. Residual: no pepper/argon2 —
  PBKDF2 is acceptable but argon2id would be stronger.
- **JWT HS256** — `create_token` (`auth.py:44-55`): `sub`, `iat`, `exp`
  (`jwt_expire_minutes`). Threat: session hijack → short expiry + TLS.
  Residual: no refresh/revocation list — logout is client-side token
  discard; a stolen token is valid until expiry.
- **`get_current_user`** (`auth.py:58-75`): decode → load user → 401.
  `require_roles` exists but all routes force applicant scope anyway.

## Authorization / isolation

- Every resource query filters `user_id`; missing/foreign ID → **404**
  (`applicant.py` throughout). Threat: IDOR/BOLA enumeration — 404 vs 403
  avoids confirming existence.
- `role` forced to `applicant` server-side on register — clients can't
  self-elevate.

## Upload security (the hardened path)

Order verified in `applicant.py` upload + `utils/uploads.py` +
`services/scanner.py`:

1. `ensure_uploads_enabled()` — `UPLOADS_ENABLED=false` kill switch.
2. `read_and_validate()` — extension ∈ {.pdf,.docx}, size ≤
   `MAX_UPLOAD_BYTES` (read capped at limit+1 → 413), MIME/magic-byte
   sniffing.
3. `scan_bytes()` — clamd INSTREAM protocol over TCP
   (`CLAMAV_HOST`/`CLAMAV_PORT`); `MalwareDetected` → reject;
   `ScannerUnavailable` → **503 when `CLAMAV_REQUIRED=true`** — uploads
   never proceed unscanned in prod. `scan_counters()` exposes metrics.
4. Opaque `generate_key()` storage key — filename never touches the key;
   `validate_key()` blocks traversal.
5. `MAX_REQUEST_BYTES` (default 10MB) middleware cap → 413;
   `MAX_JD_CHARS` (50k) cap on JD text.

Residual risks: zip-bomb-style DOCX handled by `MAX_ZIP_*` settings;
clamd is a single point of failure (fail-closed by design); parser bugs
on malformed files bounded by `parser_guard` timeout.

## Rate limiting

`app/ratelimit.py` (slowapi): per-route limits, `RATE_LIMIT_PUBLIC_READ/
WRITE`, auth endpoints stricter. `RATE_LIMIT_STORAGE_URI` → Redis for
shared counters across replicas; unreachable Redis degrades to per-process
limits (logged). Residual: memory backend resets on restart — documented.

## Transport & browser security

- CORS: explicit `ALLOWED_ORIGINS`, no credentials, no wildcards in prod
  (startup validation fails closed — `config.py`).
- Security headers middleware (`main.py:135+`): nosniff, DENY frame,
  Referrer-Policy, `no-store` on `/api/`, HSTS in production.
- `/docs` (Swagger) disabled in production.

## Data protection

- Storage: private bucket (no public ACL), opaque keys, authenticated
  downloads only, sanitized `Content-Disposition` filenames.
- Logs: `request_context` correlation IDs; `audit.py` sanitizes metadata
  (secrets stripped, ~2KB cap); no resume content in logs.
- `auth_tokens` store SHA-256 hashes only — DB leak doesn't expose tokens.

## Error handling & reliability

- Global handlers (`main.py:192-210`): HTTPException → structured error;
  unexpected → 500 without internals leak.
- `delete_with_retry` (3 attempts, exp. backoff) for storage deletes.
- `maybe_sweep` GC failures logged, never fatal to uploads.
- `/health` → liveness + DB check (`main.py:238`); Render health-checks it.

## Remaining risks (honest)

- No refresh-token rotation / token denylist.
- Email delivery is log-based outside production — no SMTP integration yet.
- Rate limits per-process unless Redis configured.
- `sessionStorage` JWT → XSS exfiltration possible (mitigated by React
  escaping + CSP-lite headers, but no strict CSP header verified).
