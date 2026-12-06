# 10 — Engineering Challenges (verified from git history + code)

Only challenges with evidence in commits, tests, comments, or docs.

## C1 — Alias-shadowing in skill matching

- **Problem**: generic aliases could claim skills before dedicated
  canonicals were checked, mis-attributing matches.
- **Fix**: `skill_vocabulary.py` ordering — dedicated canonical wins over
  generic alias claims.
- **Evidence**: README "How matching works" + `canonical_skill`/
  `find_skills_in_text` structure.
- **Tested by**: `test_pipeline.py` skill cases.

## C2 — Experience duration double-counting

- **Problem**: overlapping/abutting roles inflated years-of-experience.
- **Fix**: `resume_parser.py`/`resume_document.py` merge date-range
  intervals — abutting roles count once, career gaps excluded.
- **Tested by**: parser tests asserting `exp_within_1yr` in eval +
  `test_pipeline.py`.

## C3 — Dormant HR schema removal (the big one)

- **Problem**: earlier iterations left 12 recruitment/anonymous tables +
  models + routes; product pivoted to applicant-only.
- **Fix**: deleted routers/models/services; wrote irreversible Alembic
  migration `d4e5f6a7b8c9` dropping tables + `audit_events.organization_id`;
  rewrote `retention.py`/`storage_gc.py` to the new schema; kept audit rows.
- **Evidence**: commit `585d3fb2` (+5,042/−12,538, 94 files); migration
  verified on fresh DB and on old-schema-with-data (audit preserved).
- **Lesson**: destructive migrations need backup warning + data-preservation
  verification — both done.

## C4 — `storage_gc` referencing nonexistent column

- **Problem**: after the schema drop, GC code referenced a removed
  attribute (`resume_storage_key` vs actual `storage_key`).
- **Fix**: repointed to `UserResume.storage_key`/`UserResumeDocument.
  storage_key`; covered by `test_upload_security.py` GC test.
- **Lesson**: grep for model attribute usage before/after schema changes;
  tests caught it immediately.

## C5 — Mandatory malware scanning rollout

- **Problem**: uploads must never be parsed unscanned, but clamd may be
  unreachable.
- **Fix**: commit `aed97158` "Enable mandatory ClamAV scanning" —
  `CLAMAV_REQUIRED=true` → `ScannerUnavailable` → HTTP 503 (fail closed);
  `scan_counters()` observability; compose runs real clamd.
- **Tested by**: `test_scanner.py`, `test_upload_security.py` scanner-down
  cases.

## C6 — Frontend/backend contract drift during pivot

- **Problem**: parallel sessions produced mismatched API client names
  (`resumeApi` vs `applicantResumeApi`) and orphaned components
  (`PublicScreening.tsx`).
- **Fix**: reconciled `api.ts` exports to what pages import; deleted dead
  anonymous exports once the orphan was removed; e2e helpers rewritten for
  authenticated flow; stale public specs deleted.
- **Lesson**: single typed client (`lib/api.ts`) + tsc build gate caught
  drift; unused-import lint errors flagged in-flight work.

## C7 — Dependency vulnerabilities

- **Problem**: `npm audit` showed 22 vulns (1 critical) in frontend deps.
- **Fix**: `npm audit fix` + targeted bumps (postcss, typescript-eslint) →
  0 vulnerabilities; backend already pinned via `requirements*.lock` +
  `pip-audit` in CI.
- **Evidence**: requirements.txt comments document pinned floors for
  PYSEC advisories (python-multipart, pydantic-settings, PyJWT,
  python-dotenv, PyMuPDF `<2`).

## C8 — Build-time config enforcement

- **Problem**: forgetting `VITE_API_BASE_URL` produces a bundle pointing
  at localhost/nowhere.
- **Fix**: `vite.config.ts` fails the build without it and rejects
  localhost values; CI sets it.

## C9 — PDF pagination pitfalls

- **Problem**: naive PDF gen clips text/overlaps on multi-page resumes.
- **Fix**: PyMuPDF Story API flow layout (`resume_pdf.py`), 5 templates
  with tested margins/typography, link annotations post-pass.
- **Tested by**: `test_resume_pdf.py`.

## C10 — Orphaned storage objects

- **Problem**: crash-between-DB-write-and-file-write (and legacy deleted
  features) leave unreferenced objects.
- **Fix**: `storage_gc.py` sweep on upload, 24h age gate,
  `GC_SWEEP_INTERVAL_SECONDS` throttle; `retention.py` rewritten post-drop.
- **Tested by**: GC test in `test_upload_security.py`.
