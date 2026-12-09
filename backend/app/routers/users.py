"""Admin management of user accounts, invites, bulk students, and password resets."""

from __future__ import annotations

import csv
import io
import re
import secrets

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.models import AdminAccount, Section, User
from app.security import hash_password, require_admin

router = APIRouter(prefix="/api/users", tags=["users"])

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_INVITE_ROLES = {"teacher", "student"}


class UserInviteRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    email: str = Field(..., min_length=3, max_length=255)
    role: str


class BulkUsersRequest(BaseModel):
    csv: str


def _clean_email(value: str) -> str:
    return value.strip().lower()


def _valid_email(value: str) -> bool:
    return bool(_EMAIL.fullmatch(value))


def _temporary_password() -> str:
    return secrets.token_urlsafe(9)


def _user_dict(user: User, temporary_password: str | None = None) -> dict:
    section_name = user.section.name if user.section is not None else None
    payload = {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "role": user.role,
        "is_active": user.is_active,
        "section_id": user.section_id,
        "section_name": section_name,
    }
    if temporary_password is not None:
        payload["temporary_password"] = temporary_password
    return payload


def _load_user(db: Session, user_id: int) -> User | None:
    return db.scalar(
        select(User).where(User.id == user_id).options(selectinload(User.section))
    )


@router.get("")
def list_users(
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[dict]:
    """List people without password hashes."""
    users = db.scalars(select(User).options(selectinload(User.section)).order_by(User.name, User.id)).all()
    return [_user_dict(user) for user in users]


@router.post("", status_code=201)
def invite_user(
    payload: UserInviteRequest,
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    """Create one teacher or student and return a temporary password once."""
    name = payload.name.strip()
    email = _clean_email(payload.email)
    role = payload.role.strip().lower()
    if not name:
        raise HTTPException(status_code=400, detail="Name is required.")
    if role not in _INVITE_ROLES:
        raise HTTPException(status_code=400, detail="Role must be teacher or student.")
    if not _valid_email(email):
        raise HTTPException(status_code=400, detail="Email is not valid.")
    if db.scalar(select(User.id).where(User.email == email)) is not None:
        raise HTTPException(status_code=409, detail="Email is already used.")

    temporary = _temporary_password()
    user = User(
        name=name,
        email=email,
        password_hash=hash_password(temporary),
        role=role,
        is_active=True,
    )
    db.add(user)
    db.commit()
    created = _load_user(db, user.id)
    return _user_dict(created or user, temporary)


@router.post("/bulk")
def bulk_create_students(
    payload: BulkUsersRequest,
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    """Create a student for each valid CSV line and report the others."""
    reader = csv.reader(io.StringIO(payload.csv))
    parsed: list[tuple[int, list[str]]] = []
    for line_number, row in enumerate(reader, start=1):
        cells = [cell.strip() for cell in row]
        if not any(cells):
            continue
        parsed.append((line_number, cells))

    if parsed and parsed[0][1][0].lower() in {"name", "student", "student name"}:
        parsed = parsed[1:]

    known_emails = {email for email in db.scalars(select(User.email)).all()}
    created: list[dict] = []
    errors: list[dict[str, str | int]] = []
    pending: list[tuple[User, str]] = []

    for line_number, cells in parsed:
        if len(cells) < 3 or not cells[0] or not cells[1] or not cells[2]:
            errors.append({"row": line_number, "message": "Name, email, and section are required."})
            continue
        name, email, section_name = cells[0], _clean_email(cells[1]), cells[2]
        if not _valid_email(email):
            errors.append({"row": line_number, "message": "Email is not valid."})
            continue
        if email in known_emails:
            errors.append({"row": line_number, "message": "Email is already used."})
            continue
        matches = db.scalars(select(Section).where(Section.name == section_name)).all()
        if len(matches) == 0:
            errors.append({"row": line_number, "message": f"No section named '{section_name}'."})
            continue
        if len(matches) > 1:
            errors.append(
                {"row": line_number, "message": f"Section name '{section_name}' matches more than one section."}
            )
            continue
        temporary = _temporary_password()
        user = User(
            name=name,
            email=email,
            password_hash=hash_password(temporary),
            role="student",
            is_active=True,
            section_id=matches[0].id,
        )
        db.add(user)
        pending.append((user, temporary))
        known_emails.add(email)

    db.commit()
    for user, temporary in pending:
        loaded = _load_user(db, user.id)
        created.append(_user_dict(loaded or user, temporary))
    return {"created": created, "errors": errors}


@router.post("/{user_id}/reset-password")
def reset_password(
    user_id: int,
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Set a new password, store only its hash, and return the password once."""
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found.")
    temporary = _temporary_password()
    password_hash = hash_password(temporary)
    user.password_hash = password_hash
    if user.role == "admin":
        account = db.scalar(select(AdminAccount).where(AdminAccount.username == "admin"))
        if account is not None:
            account.password_hash = password_hash
    db.commit()
    return {"password": temporary}
