"""Helpers for safely flagging saved schedules as stale when inputs change."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Schedule


def mark_schedules_stale(db: Session, reason: str, semester: int | None = None) -> int:
    """Flag saved schedules as stale without mutating or corrupting their stored sessions."""
    stmt = select(Schedule)
    if semester is not None:
        stmt = stmt.where(Schedule.semester == semester)
    schedules = db.scalars(stmt).all()
    count = 0
    for sched in schedules:
        sched.is_stale = True
        sched.stale_reason = reason
        count += 1
    return count
