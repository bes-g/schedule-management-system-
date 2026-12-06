"""Teacher change requests, notifications, and admin decisions."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AdminAccount, ChangeRequest, Notification, Teacher
from app.schemas import (
    ChangeRequestCreate,
    ChangeRequestDecision,
    ChangeRequestOut,
    NotificationOut,
)
from app.security import require_admin, require_teacher

router = APIRouter(tags=["change requests"])


@router.post("/api/me/change-requests", response_model=ChangeRequestOut, status_code=status.HTTP_201_CREATED)
def create_change_request(
    payload: ChangeRequestCreate,
    teacher: Teacher = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> ChangeRequest:
    request = ChangeRequest(teacher_id=teacher.id, request_text=payload.request_text.strip())
    if not request.request_text:
        raise HTTPException(status_code=422, detail="Request text cannot be empty.")
    db.add(request)
    db.commit()
    db.refresh(request)
    return request


@router.get("/api/me/change-requests", response_model=list[ChangeRequestOut])
def list_my_change_requests(
    teacher: Teacher = Depends(require_teacher), db: Session = Depends(get_db)
) -> list[ChangeRequest]:
    return list(
        db.scalars(
            select(ChangeRequest)
            .where(ChangeRequest.teacher_id == teacher.id)
            .order_by(ChangeRequest.created_at.desc(), ChangeRequest.id.desc())
        ).all()
    )


@router.get("/api/me/notifications", response_model=list[NotificationOut])
def list_my_notifications(
    teacher: Teacher = Depends(require_teacher), db: Session = Depends(get_db)
) -> list[Notification]:
    return list(
        db.scalars(
            select(Notification)
            .where(Notification.teacher_id == teacher.id)
            .order_by(Notification.created_at.desc(), Notification.id.desc())
        ).all()
    )


@router.post("/api/me/notifications/{notification_id}/read", response_model=NotificationOut)
def mark_notification_read(
    notification_id: int,
    teacher: Teacher = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> Notification:
    notification = db.scalar(
        select(Notification).where(
            Notification.id == notification_id, Notification.teacher_id == teacher.id
        )
    )
    if not notification:
        raise HTTPException(status_code=404, detail="Notification not found.")
    notification.is_read = True
    db.commit()
    db.refresh(notification)
    return notification


@router.post("/api/change-requests/{request_id}/decision", response_model=ChangeRequestOut)
def decide_change_request(
    request_id: int,
    payload: ChangeRequestDecision,
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ChangeRequest:
    request = db.get(ChangeRequest, request_id)
    if not request:
        raise HTTPException(status_code=404, detail="Change request not found.")
    request.status = payload.status
    request.note = payload.note
    db.add(
        Notification(
            teacher_id=request.teacher_id,
            change_request_id=request.id,
            type="change_request_decision",
            status=request.status,
            note=request.note,
        )
    )
    db.commit()
    db.refresh(request)
    return request
