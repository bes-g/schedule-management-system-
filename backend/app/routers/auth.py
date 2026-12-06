"""Admin authentication endpoints using salted scrypt hashes and signed HTTP-only cookies."""

from __future__ import annotations

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import AdminAccount, Teacher, TeacherCredential
from app.schemas import (
    AuthStatusResponse,
    ChangePasswordRequest,
    LoginRequest,
    TeacherLoginRequest,
)
from app.security import (
    create_session_token,
    hash_password,
    require_admin,
    verify_password,
    verify_session_token,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.get("/me", response_model=AuthStatusResponse)
def get_auth_status(
    session_token: str | None = Cookie(default=None, alias=settings.SESSION_COOKIE_NAME),
) -> AuthStatusResponse:
    """Return whether the current browser session holds a valid admin cookie."""
    username = verify_session_token(session_token)
    if username and username.startswith("teacher:"):
        return AuthStatusResponse(authenticated=False, username=None)
    return AuthStatusResponse(authenticated=bool(username), username=username)


@router.post("/login", response_model=AuthStatusResponse)
def login(payload: LoginRequest, response: Response, db: Session = Depends(get_db)) -> AuthStatusResponse:
    """Authenticate the admin password and set an HTTP-only session cookie."""
    account = db.scalar(select(AdminAccount).where(AdminAccount.username == "admin"))
    if not account or not verify_password(payload.password, account.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect admin password.",
        )

    token = create_session_token(account.username)
    response.set_cookie(
        key=settings.SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        max_age=settings.SESSION_TTL_SECONDS,
        path="/",
    )
    return AuthStatusResponse(authenticated=True, username=account.username)


@router.post("/logout", response_model=AuthStatusResponse)
def logout(response: Response) -> AuthStatusResponse:
    """Clear the admin session cookie."""
    response.delete_cookie(key=settings.SESSION_COOKIE_NAME, path="/")
    return AuthStatusResponse(authenticated=False, username=None)


@router.post("/teacher/login")
def teacher_login(
    payload: TeacherLoginRequest,
    response: Response,
    db: Session = Depends(get_db),
) -> dict[str, int | str]:
    """Authenticate a teacher portal account and set its session cookie."""
    matching_teachers = db.scalars(
        select(Teacher)
        .where(func.lower(Teacher.name) == payload.name.strip().lower())
        .limit(2)
    ).all()
    teacher = matching_teachers[0] if len(matching_teachers) == 1 else None
    credential = db.get(TeacherCredential, teacher.id) if teacher else None
    if (
        not teacher
        or not teacher.is_active
        or not credential
        or not verify_password(payload.password, credential.password_hash)
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect teacher name or password.",
        )

    response.set_cookie(
        key=settings.TEACHER_SESSION_COOKIE_NAME,
        value=create_session_token(f"teacher:{teacher.id}"),
        httponly=True,
        samesite="lax",
        max_age=settings.SESSION_TTL_SECONDS,
        path="/",
    )
    return {"authenticated": True, "teacher_id": teacher.id, "teacher_name": teacher.name}


@router.get("/teacher/me")
def get_teacher_auth_status(
    session_token: str | None = Cookie(default=None, alias=settings.TEACHER_SESSION_COOKIE_NAME),
    db: Session = Depends(get_db),
) -> dict[str, int | str | bool | None]:
    """Return the current teacher session, if valid."""
    subject = verify_session_token(session_token)
    if not subject or not subject.startswith("teacher:"):
        return {"authenticated": False, "teacher_id": None, "teacher_name": None}
    try:
        teacher = db.get(Teacher, int(subject.removeprefix("teacher:")))
    except ValueError:
        teacher = None
    if not teacher or not teacher.is_active:
        return {"authenticated": False, "teacher_id": None, "teacher_name": None}
    return {"authenticated": True, "teacher_id": teacher.id, "teacher_name": teacher.name}


@router.post("/teacher/logout")
def teacher_logout(response: Response) -> dict[str, bool]:
    """Clear the teacher portal session without affecting the admin session."""
    response.delete_cookie(key=settings.TEACHER_SESSION_COOKIE_NAME, path="/")
    return {"authenticated": False}


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    account: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Update the admin password after verifying the current password."""
    if not verify_password(payload.old_password, account.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect.",
        )
    account.password_hash = hash_password(payload.new_password)
    db.commit()
    return {"message": "Admin password updated successfully."}
