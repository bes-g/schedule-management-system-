"""Read-only teacher session and room suggestion endpoints."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.models import AppSetting, Room, Schedule, ScheduledSession, Teacher, TimeSlot
from app.security import require_teacher
from app.services.seed_service import DEFAULT_WORKING_DAYS

router = APIRouter(prefix="/api/me", tags=["teacher portal"])


def _read_json(raw: str | None, fallback: Any) -> Any:
    try:
        return json.loads(raw) if raw else fallback
    except (TypeError, json.JSONDecodeError):
        return fallback


def _published_schedule(db: Session) -> Schedule | None:
    return db.scalar(
        select(Schedule)
        .where(Schedule.status == "published")
        .options(selectinload(Schedule.sessions).selectinload(ScheduledSession.section_links))
        .order_by(Schedule.updated_at.desc(), Schedule.id.desc())
        .limit(1)
    )


def _session_response(session: ScheduledSession) -> dict[str, Any]:
    return {
        "id": session.id,
        "course_code": session.course_code,
        "course_title": session.course_title,
        "day": session.day,
        "slot_code": session.slot_code,
        "slot_label": session.slot_label,
        "start_time": session.start_time,
        "end_time": session.end_time,
        "room_name": session.room_name,
        "year": session.year,
        "section_label": session.section_label,
    }


def _to_min(hhmm: str) -> int:
    hour, minute = hhmm.split(":")
    return int(hour) * 60 + int(minute)


def _section_names(session: ScheduledSession) -> set[str]:
    return {link.section_name for link in session.section_links} or {
        part.strip() for part in session.section_label.split("&") if part.strip()
    }


@router.get("/sessions")
def list_my_sessions(
    teacher: Teacher = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """List this teacher's sessions in the currently published schedule."""
    schedule = _published_schedule(db)
    if not schedule:
        return []
    return [
        _session_response(session)
        for session in schedule.sessions
        if session.teacher_id == teacher.id
    ]


@router.get("/sessions/{session_id}/suggestions")
def suggest_session_placements(
    session_id: int,
    teacher: Teacher = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """Suggest available day, slot, and room combinations without modifying the schedule."""
    schedule = _published_schedule(db)
    session = next(
        (
            candidate
            for candidate in schedule.sessions
            if candidate.id == session_id and candidate.teacher_id == teacher.id
        ),
        None,
    ) if schedule else None
    if not session:
        raise HTTPException(status_code=404, detail="Session not found for this teacher.")

    snapshot = _read_json(schedule.config_snapshot_json, {})
    working_days = snapshot.get("working_days") if isinstance(snapshot, dict) else None
    if not isinstance(working_days, list) or not working_days:
        setting = db.get(AppSetting, "working_days")
        working_days = _read_json(setting.value_json if setting else None, DEFAULT_WORKING_DAYS)
    if not isinstance(working_days, list):
        working_days = DEFAULT_WORKING_DAYS

    availability = _read_json(teacher.availability_json, {})
    has_availability = isinstance(availability, dict) and bool(availability)
    slots = db.scalars(
        select(TimeSlot)
        .where(TimeSlot.is_active.is_(True))
        .order_by(TimeSlot.sort_order, TimeSlot.start_time, TimeSlot.id)
    ).all()
    rooms = db.scalars(
        select(Room)
        .where(Room.is_active.is_(True), Room.room_type == session.room_type)
        .order_by(Room.name, Room.id)
    ).all()
    rooms = [room for room in rooms if room.capacity >= session.student_count]
    candidates = [
        other for other in schedule.sessions if other.id != session.id
    ]
    suggestions: list[dict[str, Any]] = []

    for day in working_days:
        if not isinstance(day, str):
            continue
        for slot in slots:
            if has_availability:
                available_codes = availability.get(day, [])
                if not isinstance(available_codes, list) or slot.code not in available_codes:
                    continue
            start, end = _to_min(slot.start_time), _to_min(slot.end_time)
            for room in rooms:
                available = True
                for other in candidates:
                    if other.day != day:
                        continue
                    other_start, other_end = _to_min(other.start_time), _to_min(other.end_time)
                    if not (start < other_end and other_start < end):
                        continue
                    if other.room_id == room.id or (
                        other.room_id is None and other.room_name == room.name
                    ):
                        available = False
                        break
                    if other.teacher_id == session.teacher_id or (
                        other.teacher_id is None
                        and session.teacher_name != "TBA"
                        and other.teacher_name == session.teacher_name
                    ):
                        available = False
                        break
                    if other.year == session.year and _section_names(session) & _section_names(other):
                        available = False
                        break
                if available:
                    suggestions.append(
                        {
                            "day": day,
                            "slot_id": slot.id,
                            "slot_code": slot.code,
                            "slot_label": slot.label,
                            "start_time": slot.start_time,
                            "end_time": slot.end_time,
                            "room_id": room.id,
                            "room_name": room.name,
                            "room_type": room.room_type,
                            "capacity": room.capacity,
                        }
                    )

    return suggestions
