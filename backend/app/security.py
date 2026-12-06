"""Salted scrypt password hashing and HMAC-signed session token helpers."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time

from fastapi import Cookie, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import AdminAccount, Teacher


def hash_password(password: str) -> str:
    """Hash a password using salted scrypt with fixed safe parameters."""
    salt = secrets.token_hex(16)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt.encode("utf-8"),
        n=16384,
        r=8,
        p=1,
        dklen=32,
    )
    return f"scrypt${salt}${base64.b64encode(derived).decode('ascii')}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a candidate password against a stored salted scrypt hash."""
    try:
        algo, salt, expected_b64 = stored_hash.split("$", 2)
    except ValueError:
        return False
    if algo != "scrypt":
        return False
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt.encode("utf-8"),
        n=16384,
        r=8,
        p=1,
        dklen=32,
    )
    actual_b64 = base64.b64encode(derived).decode("ascii")
    return hmac.compare_digest(actual_b64, expected_b64)


def create_session_token(username: str) -> str:
    """Create an HMAC-SHA256 signed session cookie token."""
    payload = {
        "sub": username,
        "exp": int(time.time()) + settings.SESSION_TTL_SECONDS,
        "nonce": secrets.token_hex(8),
    }
    raw = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8")).decode("ascii")
    sig = hmac.new(settings.SECRET_KEY.encode("utf-8"), raw.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{raw}.{sig}"


def create_teacher_session_token(teacher_id: int) -> str:
    """Create a session token scoped to one teacher account."""
    return create_session_token(f"teacher:{teacher_id}")


def verify_session_token(token: str | None) -> str | None:
    """Return the authenticated username if the token is valid and unexpired."""
    if not token or "." not in token:
        return None
    raw, sig = token.rsplit(".", 1)
    expected = hmac.new(settings.SECRET_KEY.encode("utf-8"), raw.encode("ascii"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        return None
    try:
        payload = json.loads(base64.urlsafe_b64decode(raw.encode("ascii")).decode("utf-8"))
    except Exception:
        return None
    if int(payload.get("exp", 0)) < int(time.time()):
        return None
    return payload.get("sub")


def require_admin(
    session_token: str | None = Cookie(default=None, alias=settings.SESSION_COOKIE_NAME),
    db: Session = Depends(get_db),
) -> AdminAccount:
    """FastAPI dependency enforcing an authenticated admin session."""
    username = verify_session_token(session_token)
    if not username:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Admin authentication required.",
        )
    account = db.scalar(select(AdminAccount).where(AdminAccount.username == username))
    if not account:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid admin session.",
        )
    return account


def require_teacher(
    session_token: str | None = Cookie(default=None, alias=settings.SESSION_COOKIE_NAME),
    db: Session = Depends(get_db),
) -> Teacher:
    """FastAPI dependency enforcing an authenticated teacher session."""
    subject = verify_session_token(session_token)
    if not subject or not subject.startswith("teacher:"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Teacher authentication required.",
        )
    try:
        teacher_id = int(subject.removeprefix("teacher:"))
    except ValueError:
        teacher_id = 0
    teacher = db.get(Teacher, teacher_id)
    if not teacher or not teacher.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid teacher session.",
        )
    return teacher
