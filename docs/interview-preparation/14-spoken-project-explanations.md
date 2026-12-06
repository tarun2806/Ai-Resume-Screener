# 14 — Spoken Project Explanations

All scripts use only verified implementation details.

## 30-second intro

> "AI ScreenX is an AI-powered resume analysis and improvement platform.
> A job seeker creates an account, uploads their resume, pastes a target
> job description, and gets an explainable compatibility score — matched
> skills, missing requirements, experience and education fit — plus
> grounded suggestions to improve it. They edit the resume in a live
> builder and download a professional PDF. It's a React and FastAPI app
> with deterministic scoring, private file storage, and mandatory malware
> scanning on every upload."

## 60-second explanation

> "The product is applicant-facing — the job seeker is the customer, not
> a recruiter. The stack is React 19 and TypeScript on the front, FastAPI
> with SQLAlchemy on the back, PostgreSQL in production and SQLite in
> dev. When a user uploads a resume it goes through a strict pipeline:
> type and size validation, then a mandatory ClamAV malware scan that
> fails closed if the scanner is unreachable, then private object storage
> under an opaque key. For analysis, we don't use a black-box model — we
> run a deterministic scoring pipeline: a canonical skill vocabulary with
> alias normalization, a skill ontology for partial credit on related
> skills, TF-IDF cosine similarity between resume and job description,
> experience and education fit, combined with fixed published weights.
> Every score carries its scoring version, so results are reproducible
> and every point is explainable. The improvement engine only suggests
> changes grounded in what's actually on the resume — it can't invent
> employers, degrees, or metrics — and the user reviews, edits, previews
> live, and exports one of five PDF templates."

## 90-second technical explanation

> "Architecturally it's a stateless FastAPI service behind JWT auth,
> serving a Vite-built React SPA deployed on Vercel, with the API on
> Render and a Docker Compose stack that mirrors production locally —
> Postgres, an S3-compatible store via s3mock, and real ClamAV. Data is
> seven tables: users, profiles, resumes, analyses, documents, auth
> tokens, and audit events — the recruitment-era tables were dropped by
> an explicit Alembic migration. The matching engine is deliberately
> deterministic: scikit-learn's TF-IDF vectorizer is fitted per
> comparison on just the resume and job-description texts, skills are
> canonicalized through a 150-skill vocabulary with an alias map and a
> related-skill ontology giving graded partial credit, experience is
> computed by merging date intervals so overlapping roles don't
> double-count, education uses a degree hierarchy, and everything is
> combined into scoring-v2 with weights 0.45 skill, 0.20 experience,
> 0.15 education, 0.15 semantic, 0.05 preferred. There are no trained
> model artifacts anywhere — that's a feature: reproducible, auditable,
> cheap. Quality is enforced by 157 backend tests, 11 Playwright end-to-
> end tests on isolated servers, and an evaluation harness measuring
> parser accuracy, ranking metrics, score determinism, and fairness
> deltas under identity-marker swaps."

## 3-minute architecture explanation

> "The frontend is a single-page React 19 app — landing page, auth,
> then a workspace with dashboard, analysis, resume builder, document
> versions, profile, and settings. All API calls go through one typed
> Axios client, and the JWT lives in session storage. On the backend,
> FastAPI exposes three routers — auth, profile, and the applicant
> surface — with business logic isolated in services so routers stay
> thin. Every workspace route requires a valid token, and every query
> is filtered by user ID, so cross-user access returns 404 rather than
> leaking existence.
>
> The upload path is the security-critical part. A resume file passes
> extension and MIME validation, a magic-byte check, a size cap, then a
> mandatory clamd INSTREAM scan — and if the scanner is unreachable in
> production, the request fails with 503 rather than parsing unscanned
> content. Only then is it written to object storage under an opaque
> server-generated key; the user's filename is never used. Locally that's
> a filesystem backend; in production it's any S3-compatible private
> bucket. Originals are immutable — every edit or export creates a new
> versioned document row, and account deletion removes rows and storage
> objects, with a background sweep collecting orphans older than 24
> hours.
>
> For analysis, the resume text and job description flow into a
> deterministic pipeline. The parser extracts contact, summary, skills,
> experience entries with merged date intervals, projects, education,
> and certifications into a structured ResumeDocument. The JD side
> extracts required versus preferred skills, minimum years, and degree
> requirements. The scorer combines canonical skill overlap — with an
> ontology giving partial credit for related skills — TF-IDF cosine
> similarity, experience fit against the JD minimum, education fit via
> a degree hierarchy, and preferred-skill coverage, weighted as
> scoring-v2. The result is stored as a full snapshot including the
> scoring version, so any analysis can be reproduced or compared across
> scoring changes.
>
> The improvement side never invents facts: suggestions are either
> deterministic transformations of verified resume content — like
> reordering bullets by JD relevance — or prompts asking the applicant
> to supply missing information. In the builder, edits happen on the
> structured document with full undo history, a live preview rendered
> by the same HTML pipeline the PDF uses, and export through PyMuPDF's
> Story layout into five professional templates with clickable links
> and proper multi-page pagination."

## 5-minute complete walkthrough

> "I'll trace one full journey. A user lands on the marketing page,
> registers with email and password — we store a PBKDF2 hash and issue
> an HS256 JWT. They can verify their email and reset their password
> through single-use hashed tokens; outside production those links are
> delivered via the application log for development.
>
> In the workspace they maintain a career profile — sections stored as
> JSON, optionally pre-filled by importing a resume. They upload a
> resume to their library: the file goes through validation, malware
> scanning, and private storage, and we parse it into a structured
> document so the builder can edit it later.
>
> For analysis they pick that resume and paste a job description.
> The backend loads the stored parse, extracts the JD's required and
> preferred skills, minimum years, and degree needs, then runs the
> scoring pipeline. Skills are matched through a canonical vocabulary
> with alias normalization — so 'JS' and 'JavaScript' unify — and the
> ontology gives partial credit when a resume shows an adjacent skill.
> TF-IDF cosine measures overall textual similarity between resume and
> JD, fitted fresh per comparison. Experience fit compares merged
> employment intervals against the JD minimum; education fit uses a
> degree hierarchy where a master's satisfies a bachelor's requirement
> but not vice versa. These combine into the weighted score with full
> provenance stored.
>
> The result page shows the score, the verdict, exactly which required
> and preferred skills matched with evidence snippets from the resume
> text, what's missing, how experience and education compare, the
> extraction confidence, and honest limitations — including the caveat
> that missing evidence doesn't prove a missing skill.
>
> From there they can generate improvement suggestions — things like
> quantifying bullet points, completing empty sections, or drafting a
> summary strictly from verified content — each tagged with a category
> and severity. They accept, edit, or dismiss them.
>
> In the builder they edit the structured document directly — add,
> remove, reorder sections — with undo/redo, a live HTML preview in an
> iframe rendered by the same code path as the final PDF, and a choice
> of five templates. Exporting renders through PyMuPDF's Story engine
> into a real multi-page PDF with clickable links, stores it privately,
> and records a new version row — the original upload is never touched.
> They can re-analyze the improved resume against the same or a new JD,
> browse their history, and delete individual items or their entire
> account, which cascades to every stored file.
>
> Under the hood: 157 backend tests covering the security paths, 11
> end-to-end tests running against isolated servers, an evaluation
> suite measuring parsing accuracy and ranking quality plus fairness
> and determinism probes, and CI that audits dependencies on every
> push. The deliberate trade-off throughout is determinism over
> model complexity — we give up some semantic nuance for scores that
> are reproducible, explainable, and free to run."

## For a non-technical interviewer

> "Think of it like a very honest career coach. You give it your
> resume and the job you want. It reads both, tells you a score, but
> more importantly shows its work — which skills you have evidence
> for, which the job wants that your resume doesn't mention, and
> whether your experience and education line up. Then it suggests
> concrete improvements — but only based on what's really in your
> resume; it won't make things up. You can edit everything yourself,
> watch a live preview, and download a polished PDF. Your files are
> private, scanned for viruses before they're even opened, and you can
> delete everything with one click."

## For a senior engineer

> "The interesting engineering choices: fail-closed malware scanning —
> uploads get a 503 if clamd is unreachable rather than parsing
> unscanned; immutable originals with versioned document rows plus an
> orphan-object GC sweep for crash consistency; CPU-bound parsing and
> scoring pushed off the event loop; and a scoring pipeline that's
> deliberately deterministic — TF-IDF fitted per comparison, canonical
> skill vocabulary with ontology-based partial credit, degree hierarchy
> for education — so every score decomposes into inspectable components
> with a version stamp. The trade-off is lexical-only semantics, which
> is documented as the top limitation with a concrete embeddings
> upgrade path. The schema went through a real product pivot — twelve
> dormant recruitment tables dropped via irreversible migration with
> data preservation verified. Test coverage is concentrated exactly
> where the risk is: upload security, auth isolation, deletion paths."
