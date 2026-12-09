"""Dashboard overview endpoint aggregating seeded/live department resource counts."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AdminAccount, AppSetting, Course, Room, Schedule, Section, Semester, Teacher, TimeSlot
from app.schemas import DashboardSummaryResponse, TimeSlotSummary
from app.security import require_admin

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


def _read_setting(db: Session, key: str, fallback):
    row = db.get(AppSetting, key)
    if not row:
        return fallback
    try:
        return json.loads(row.value_json)
    except json.JSONDecodeError:
        return fallback


@router.get("", response_model=DashboardSummaryResponse)
def get_dashboard_summary(
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> DashboardSummaryResponse:
    """Return department resource counts, active term config, and schedule status."""
    rooms = db.scalars(select(Room)).all()
    rooms_by_type: dict[str, int] = {}
    for rm in rooms:
        if rm.is_active:
            rooms_by_type[rm.room_type] = rooms_by_type.get(rm.room_type, 0) + 1

    total_courses = db.scalar(select(func.count(Course.id))) or 0
    scheduled_courses = (
        db.scalar(
            select(func.count(Course.id)).where(
                Course.is_active.is_(True), Course.required_room_type != "none"
            )
        )
        or 0
    )
    total_teachers = db.scalar(select(func.count(Teacher.id)).where(Teacher.is_active.is_(True))) or 0
    sections = db.scalars(select(Section).where(Section.is_active.is_(True))).all()
    saved_schedules_count = db.scalar(select(func.count(Schedule.id))) or 0
    stale_schedules_count = (
        db.scalar(select(func.count(Schedule.id)).where(Schedule.is_stale.is_(True))) or 0
    )
    published = db.scalar(
        select(Schedule).where(Schedule.status == "published").order_by(Schedule.updated_at.desc()).limit(1)
    )

    academic = _read_setting(db, "academic_config", {"academic_year": 2025, "semester": 2})
    active_semester = db.scalar(select(Semester).where(Semester.is_active.is_(True)).limit(1))
    working_days = _read_setting(db, "working_days", ["mon", "tue", "wed", "thu", "fri"])
    ects_mapping = _read_setting(db, "ects_mapping", {})
    setup_status = _read_setting(db, "setup_status", {"completed": False})
    slots = db.scalars(select(TimeSlot).order_by(TimeSlot.sort_order)).all()

    return DashboardSummaryResponse(
        total_rooms=len(rooms),
        active_rooms=sum(1 for rm in rooms if rm.is_active),
        rooms_by_type=rooms_by_type,
        total_courses=total_courses,
        scheduled_courses=scheduled_courses,
        total_teachers=total_teachers,
        active_sections=len(sections),
        total_students=sum(sec.student_count for sec in sections),
        saved_schedules_count=saved_schedules_count,
        stale_schedules_count=stale_schedules_count,
        published_schedule_id=published.id if published else None,
        academic_year=int(academic.get("academic_year", 2025)),
        semester=int(academic.get("semester", 2)),
        active_semester_name=active_semester.name if active_semester else None,
        working_days=working_days,
        ects_mapping=ects_mapping,
        time_slots=[
            TimeSlotSummary(
                id=s.id,
                code=s.code,
                label=s.label,
                half_day=s.half_day,
                start_time=s.start_time,
                end_time=s.end_time,
                duration_minutes=s.duration_minutes,
                is_extended_exception=s.is_extended_exception,
                is_active=s.is_active,
                sort_order=s.sort_order,
            )
            for s in slots
        ],
        setup_completed=bool(setup_status.get("completed", False)),
    )
