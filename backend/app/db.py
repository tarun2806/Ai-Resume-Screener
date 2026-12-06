import os
from datetime import datetime, timezone

from sqlalchemy import (
    Column, Integer, String, Float, Text, DateTime, ForeignKey, create_engine, event
)
from sqlalchemy.orm import declarative_base, sessionmaker, relationship

from app.config import settings

DB_PATH = settings.database_url

def _is_sqlite(url: str) -> bool:
    return url.startswith("sqlite")


if _is_sqlite(DB_PATH):
    engine = create_engine(DB_PATH, connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_conn, _):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.close()
else:
    engine = create_engine(
        DB_PATH,
        pool_size=10,
        max_overflow=20,
        pool_pre_ping=True,
        pool_recycle=1800,
    )

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def utcnow():
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    name = Column(String(255), nullable=False)
    role = Column(String(20), nullable=False, default="applicant")  # applicant (legacy rows may hold candidate/recruiter/admin)
    email_verified = Column(Integer, default=0)  # 0/1 — SQLite-friendly bool
    created_at = Column(DateTime, default=utcnow)


class AuditEvent(Base):
    """Append-only audit log. No update/delete API exists. Never stores
    secrets, tokens, resume contents, or unnecessary PII."""
    __tablename__ = "audit_events"

    id = Column(Integer, primary_key=True, index=True)
    actor_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    actor_email = Column(String(255), default="")   # operational identifier, not full PII payload
    action = Column(String(60), nullable=False, index=True)
    resource_type = Column(String(40), default="")
    resource_id = Column(String(64), default="")
    outcome = Column(String(20), default="success")  # success|denied|failure
    request_id = Column(String(64), default="", index=True)
    metadata_json = Column(Text, default="{}")       # sanitized, small
    created_at = Column(DateTime, default=utcnow, index=True)


class UserProfile(Base):
    """Career profile for an authenticated applicant.

    One row per user (user_id unique). ``data`` is a JSON object with
    allow-listed sections (personal, contact, links, education,
    experience, internships, skills, projects, certifications,
    achievements, languages, preferences). Incomplete profiles are
    valid — sections may be empty or absent."""
    __tablename__ = "user_profiles"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), unique=True,
                     nullable=False, index=True)
    data = Column(Text, default="{}")           # JSON object of sections
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)

    user = relationship("User")


class UserResume(Base):
    """An original resume file in an applicant's library.

    Bytes are immutable once stored; ``parsed_document`` caches the
    structured ResumeDocument produced at upload time for the editor.
    Generated/edited versions live in ``user_resume_documents`` — this
    row always represents the uploaded original."""
    __tablename__ = "user_resumes"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    filename = Column(String(255), default="")
    storage_key = Column(String(300), default="", index=True)
    content_hash = Column(String(64), default="", index=True)
    size_bytes = Column(Integer, default=0)
    content_type = Column(String(120), default="")
    is_default = Column(Integer, default=0)          # 0/1 — SQLite-friendly bool
    parsed_document = Column(Text, default="{}")     # JSON ResumeDocument
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)

    user = relationship("User")


class UserAnalysis(Base):
    """One JD-vs-resume analysis owned by an applicant.

    ``match_result`` is a full snapshot (incl. scoring_version) so
    historical results survive later resume edits."""
    __tablename__ = "user_analyses"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    resume_id = Column(Integer, ForeignKey("user_resumes.id"),
                       nullable=True, index=True)   # detached on resume delete
    document_id = Column(Integer, nullable=True, index=True)  # generated version analyzed
    job_description = Column(Text, default="")
    resume_text = Column(Text, default="")
    parsed_profile = Column(Text, default="{}")
    match_result = Column(Text, default="{}")
    score = Column(Float, default=0.0, index=True)
    verdict = Column(String(40), default="")
    scoring_version = Column(String(40), default="")
    created_at = Column(DateTime, default=utcnow)

    user = relationship("User")
    resume = relationship("UserResume")


class UserResumeDocument(Base):
    """A generated/edited resume version owned by an applicant.

    ``kind`` distinguishes manual edits, AI-improved versions and PDF
    exports; ``resume_id`` links back to the source library resume when
    known. Original uploads are never modified — every render creates a
    new row."""
    __tablename__ = "user_resume_documents"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    resume_id = Column(Integer, ForeignKey("user_resumes.id"),
                       nullable=True, index=True)
    source_analysis_id = Column(Integer,
                                ForeignKey("user_analyses.id"),
                                nullable=True, index=True)
    kind = Column(String(20), default="manual")  # manual | ai_improved | export
    filename = Column(String(255), default="resume.pdf")
    template = Column(String(40), default="ats")
    document_json = Column(Text, default="{}")
    storage_key = Column(String(300), default="", index=True)
    created_at = Column(DateTime, default=utcnow)

    user = relationship("User")
    resume = relationship("UserResume")
    source_analysis = relationship("UserAnalysis")


class AuthToken(Base):
    """Single-use hashed token for password reset / email verification.

    Only the SHA-256 of the token is stored — a database leak does not
    expose usable tokens. ``used_at`` marks consumption; expiry is
    enforced at lookup time."""
    __tablename__ = "auth_tokens"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    purpose = Column(String(30), nullable=False, index=True)  # password_reset | email_verification
    token_hash = Column(String(64), nullable=False, index=True)
    expires_at = Column(DateTime, nullable=False)
    used_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utcnow)

    user = relationship("User")


def init_db():
    Base.metadata.create_all(bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
