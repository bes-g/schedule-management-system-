"""Admin authentication endpoints using salted scrypt hashes and signed HTTP-only cookies."""

from __future__ import annotations

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import AdminAccount, User
from app.schemas import AuthStatusResponse, ChangePasswordRequest, LoginRequest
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
    admin_user = db.scalar(select(User).where(User.role == "admin"))
    if admin_user is not None:
        admin_user.password_hash = account.password_hash
    db.commit()
    return {"message": "Admin password updated successfully."}
