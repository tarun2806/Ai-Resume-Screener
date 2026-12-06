import re

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from app.auth import create_token, get_current_user, hash_password, verify_password
from app.services.audit import record as audit_record
from app.db import User, get_db
from app.ratelimit import limiter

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
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }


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
