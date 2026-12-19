"""Announcement storage and audience-filtered banner endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Cookie, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import AdminAccount, Announcement, Section
from app.schemas import AnnouncementCreate, AnnouncementOut
from app.security import require_admin, verify_session_token

router = APIRouter(prefix="/api/announcements", tags=["announcements"])


def _out(row: Announcement) -> AnnouncementOut:
    return AnnouncementOut.model_validate(row, from_attributes=True)


@router.get("", response_model=list[AnnouncementOut])
def list_announcements(
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[AnnouncementOut]:
    rows = db.scalars(
        select(Announcement).order_by(Announcement.created_at.desc(), Announcement.id.desc())
    ).all()
    return [_out(row) for row in rows]


@router.post("", response_model=AnnouncementOut, status_code=status.HTTP_201_CREATED)
def create_announcement(
    payload: AnnouncementCreate,
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AnnouncementOut:
    title = payload.title.strip()
    body = payload.body.strip()
    if not title:
        raise HTTPException(status_code=400, detail="Title is required.")
    if not body:
        raise HTTPException(status_code=400, detail="Body is required.")

    year = None
    section_id = None
    if payload.audience == "year":
        if payload.year is None:
            raise HTTPException(status_code=400, detail="A year is required for this audience.")
        year = payload.year
    elif payload.audience == "section":
        if payload.section_id is None:
            raise HTTPException(status_code=400, detail="A section is required for this audience.")
        section = db.get(Section, payload.section_id)
        if not section:
            raise HTTPException(status_code=404, detail="Section not found.")
        section_id = section.id

    row = Announcement(
        title=title,
        body=body,
        audience=payload.audience,
        audience_year=year,
        audience_section_id=section_id,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _out(row)


@router.delete("/{announcement_id}")
def delete_announcement(
    announcement_id: int,
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    row = db.get(Announcement, announcement_id)
    if not row:
        raise HTTPException(status_code=404, detail="Announcement not found.")
    db.delete(row)
    db.commit()
    return {"message": "Announcement deleted."}


@router.get("/mine", response_model=list[AnnouncementOut])
def get_my_announcements(
    year: int | None = Query(default=None, ge=1, le=7),
    section_id: int | None = Query(default=None, gt=0),
    session_token: str | None = Cookie(default=None, alias=settings.SESSION_COOKIE_NAME),
    db: Session = Depends(get_db),
) -> list[AnnouncementOut]:
    """Return announcements visible to the current caller and optional public section/year filter."""
    username = verify_session_token(session_token)
    role = "public"
    if username and username.startswith("teacher:"):
        role = "teacher"
    elif username:
        role = "admin"

    rows = db.scalars(
        select(Announcement).order_by(Announcement.created_at.desc(), Announcement.id.desc())
    ).all()
    visible: list[Announcement] = []
    for row in rows:
        if row.audience in ("everyone", "public"):
            if row.audience == "public" and role != "public":
                continue
            visible.append(row)
        elif row.audience == "admin" and role == "admin":
            visible.append(row)
        elif row.audience == "teacher" and role == "teacher":
            visible.append(row)
        elif row.audience == "year" and role == "public" and year is not None:
            if row.audience_year == year:
                visible.append(row)
        elif row.audience == "section" and role == "public" and section_id is not None:
            if row.audience_section_id == section_id:
                visible.append(row)
    return [_out(row) for row in visible]
