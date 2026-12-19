"""Public read-only endpoints for students and staff viewing published schedules."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AppSetting, Schedule, ScheduledSession, TimeSlot
from app.schemas import PublishedScheduleResponse, PublishedSessionOut, TimeSlotSummary

router = APIRouter(prefix="/api/public", tags=["public"])


def _read_setting(db: Session, key: str, fallback):
    row = db.get(AppSetting, key)
    if not row:
        return fallback
    try:
        return json.loads(row.value_json)
    except json.JSONDecodeError:
        return fallback


@router.get("/schedule", response_model=PublishedScheduleResponse)
def get_published_schedule(db: Session = Depends(get_db)) -> PublishedScheduleResponse:
    """Return the latest published timetable for read-only student/staff access."""
    working_days = _read_setting(db, "working_days", ["mon", "tue", "wed", "thu", "fri"])
    lunch_window = _read_setting(
        db, "lunch_window", {"start": "12:00", "end": "13:30", "label": "Lunch Break"}
    )
    slots = db.scalars(select(TimeSlot).where(TimeSlot.is_active.is_(True)).order_by(TimeSlot.sort_order)).all()
    slot_summaries = [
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
        )
        for s in slots
    ]

    published = db.scalar(
        select(Schedule).where(Schedule.status == "published").order_by(Schedule.updated_at.desc()).limit(1)
    )
    if not published:
        return PublishedScheduleResponse(
            found=False,
            working_days=working_days,
            time_slots=slot_summaries,
            lunch_window=lunch_window,
        )

    sessions = db.scalars(
        select(ScheduledSession).where(ScheduledSession.schedule_id == published.id)
    ).all()

    return PublishedScheduleResponse(
        found=True,
        schedule_id=published.id,
        name=published.name,
        academic_year=published.academic_year,
        semester=published.semester,
        updated_at=published.updated_at,
        working_days=working_days,
        time_slots=slot_summaries,
        lunch_window=lunch_window,
        sessions=[
            PublishedSessionOut(
                id=sess.id,
                teacher_id=sess.teacher_id,
                room_id=sess.room_id,
                time_slot_id=sess.time_slot_id,
                day=sess.day,
                slot_code=sess.slot_code,
                slot_label=sess.slot_label,
                start_time=sess.start_time,
                end_time=sess.end_time,
                course_code=sess.course_code,
                course_title=sess.course_title,
                course_color=sess.course_color,
                room_name=sess.room_name,
                room_type=sess.room_type,
                teacher_name=sess.teacher_name,
                year=sess.year,
                section_label=sess.section_label,
                student_count=sess.student_count,
            )
            for sess in sessions
        ],
    )
