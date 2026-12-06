import hashlib
import logging
import re
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from app.auth import create_token, get_current_user, hash_password, verify_password
from app.config import settings
from app.services.audit import record as audit_record
from app.db import AuthToken, User, get_db
from app.ratelimit import limiter

log = logging.getLogger(__name__)

router = APIRouter()


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    name: str = Field(min_length=1, max_length=255)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


def _user_payload(user: User) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "name": user.name,
        "role": user.role,
        "email_verified": bool(user.email_verified),
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }


# ---------- password reset & email verification ----------
#
# Tokens are single-use, purpose-scoped, SHA-256 hashed at rest, and
# expire (1h reset / 24h verification). Delivery is via the application
# log (dev outbox) — there is no SMTP dependency; in production the
# operator wires log shipping or a future mailer. Non-production
# responses include ``dev_token`` so local flows and tests can complete
# without reading logs.

_TOKEN_TTL = {
    "password_reset": timedelta(hours=1),
    "email_verification": timedelta(hours=24),
}


def _naive_utcnow() -> datetime:
    """AuthToken columns are ``DateTime`` (no tz); SQLite returns naive
    datetimes, so all comparisons must use naive UTC."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _issue_auth_token(db: Session, user: User, purpose: str) -> str:
    token = secrets.token_urlsafe(32)
    db.add(AuthToken(
        user_id=user.id,
        purpose=purpose,
        token_hash=hashlib.sha256(token.encode()).hexdigest(),
        expires_at=_naive_utcnow() + _TOKEN_TTL[purpose],
    ))
    db.commit()
    return token


def _deliver_auth_link(user: User, purpose: str, token: str) -> None:
    param = "reset_token" if purpose == "password_reset" else "verify_token"
    log.info(
        "auth %s link for %s: /?%s=%s (single-use, expires soon)",
        purpose, user.email, param, token,
    )


def _consume_auth_token(db: Session, token: str, purpose: str) -> User | None:
    digest = hashlib.sha256(token.encode()).hexdigest()
    row = (db.query(AuthToken)
           .filter(AuthToken.token_hash == digest,
                   AuthToken.purpose == purpose,
                   AuthToken.used_at.is_(None))
           .first())
    if row is None or row.expires_at <= _naive_utcnow():
        return None
    user = db.query(User).filter(User.id == row.user_id).first()
    if user is None:
        return None
    row.used_at = _naive_utcnow()
    db.commit()
    return user


@router.post("/register")
@limiter.limit("10/minute")
async def register(request: Request, body: RegisterRequest, db: Session = Depends(get_db)):
    email = body.email.lower().strip()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail="Email already registered")

    user = User(
        email=email,
        password_hash=hash_password(body.password),
        name=body.name.strip(),
        role="applicant",
    )
    db.add(user)
    db.flush()
    audit_record(db, action="user_registered", actor=user,
                 resource_type="user", resource_id=user.id,
                 metadata={"role": user.role})
    db.commit()
    db.refresh(user)
    return {"token": create_token(user), "user": _user_payload(user)}


@router.post("/login")
@limiter.limit("10/minute")
async def login(request: Request, body: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == body.email.lower().strip()).first()
    if user is None or not verify_password(body.password, user.password_hash):
        audit_record(db, action="login_failed", actor=None,
                     resource_type="user", resource_id=body.email.lower().strip()[:64],
                     outcome="denied", metadata={"reason": "bad_credentials"})
        db.commit()
        raise HTTPException(status_code=401, detail="Invalid email or password")
    from app.request_context import set_actor
    set_actor(user)
    audit_record(db, action="login_success", actor=user,
                 resource_type="user", resource_id=user.id)
    db.commit()
    return {"token": create_token(user), "user": _user_payload(user)}


@router.get("/me")
async def me(user: User = Depends(get_current_user)):
    return {"user": _user_payload(user)}


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=20, max_length=200)
    password: str = Field(min_length=8, max_length=128)


class VerifyEmailRequest(BaseModel):
    token: str = Field(min_length=20, max_length=200)


@router.post("/forgot-password")
@limiter.limit("5/minute")
async def forgot_password(request: Request, body: ForgotPasswordRequest,
                          db: Session = Depends(get_db)):
    """Issue a single-use reset token. Always returns ok — never reveals
    whether the email is registered."""
    email = body.email.lower().strip()
    user = db.query(User).filter(User.email == email).first()
    dev_token = None
    if user is not None:
        token = _issue_auth_token(db, user, "password_reset")
        _deliver_auth_link(user, "password_reset", token)
        if not settings.is_production:
            dev_token = token
    audit_record(db, action="password_reset_requested", actor=None,
                 resource_type="user", resource_id=email[:64])
    db.commit()
    out = {"ok": True}
    if dev_token:
        out["dev_token"] = dev_token
    return out


@router.post("/reset-password")
@limiter.limit("10/minute")
async def reset_password(request: Request, body: ResetPasswordRequest,
                         db: Session = Depends(get_db)):
    user = _consume_auth_token(db, body.token, "password_reset")
    if user is None:
        raise HTTPException(status_code=400,
                            detail="Invalid or expired reset token")
    user.password_hash = hash_password(body.password)
    audit_record(db, action="password_reset_completed", actor=user,
                 resource_type="user", resource_id=user.id)
    db.commit()
    return {"ok": True}


@router.post("/verify-email/send")
@limiter.limit("3/minute")
async def send_verification_email(request: Request,
                                  user: User = Depends(get_current_user),
                                  db: Session = Depends(get_db)):
    if user.email_verified:
        return {"ok": True, "verified": True}
    token = _issue_auth_token(db, user, "email_verification")
    _deliver_auth_link(user, "email_verification", token)
    out = {"ok": True, "verified": False}
    if not settings.is_production:
        out["dev_token"] = token
    return out


@router.post("/verify-email/confirm")
@limiter.limit("10/minute")
async def confirm_verification_email(request: Request, body: VerifyEmailRequest,
                                     db: Session = Depends(get_db)):
    user = _consume_auth_token(db, body.token, "email_verification")
    if user is None:
        raise HTTPException(status_code=400,
                            detail="Invalid or expired verification token")
    user.email_verified = 1
    audit_record(db, action="email_verified", actor=user,
                 resource_type="user", resource_id=user.id)
    db.commit()
    return {"verified": True}
