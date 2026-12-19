"""Authenticated teacher timetable and change-request endpoints."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AppSetting, ChangeRequest, Room, Schedule, ScheduledSession, Teacher, TimeSlot
from app.schemas import (
    ChangeRequestCreate,
    ChangeRequestOut,
    PublishedSessionOut,
    RoomOut,
    TeacherWeekResponse,
    TimeSlotSummary,
)
from app.security import require_teacher
from app.services.schedule_state import mark_schedules_stale

router = APIRouter(prefix="/api/me", tags=["teacher"])


def _read_setting(db: Session, key: str, fallback):
    row = db.get(AppSetting, key)
    if not row:
        return fallback
    try:
        return json.loads(row.value_json)
    except json.JSONDecodeError:
        return fallback


def _session_out(session: ScheduledSession) -> PublishedSessionOut:
    return PublishedSessionOut(
        id=session.id,
        teacher_id=session.teacher_id,
        room_id=session.room_id,
        time_slot_id=session.time_slot_id,
        day=session.day,
        slot_code=session.slot_code,
        slot_label=session.slot_label,
        start_time=session.start_time,
        end_time=session.end_time,
        course_code=session.course_code,
        course_title=session.course_title,
        course_color=session.course_color,
        room_name=session.room_name,
        room_type=session.room_type,
        teacher_name=session.teacher_name,
        year=session.year,
        section_label=session.section_label,
        student_count=session.student_count,
        is_locked=session.is_locked,
    )


def _room_out(room: Room) -> RoomOut:
    return RoomOut(
        id=room.id,
        name=room.name,
        room_type=room.room_type,
        capacity=room.capacity,
        is_active=room.is_active,
        is_preset=room.is_preset,
        notes=room.notes,
    )


@router.get("/availability")
def get_my_availability(
    teacher: Teacher = Depends(require_teacher),
) -> dict[str, list[str]]:
    """Return the signed-in teacher's saved availability map."""
    try:
        availability = json.loads(teacher.availability_json or "{}")
    except json.JSONDecodeError:
        availability = {}
    return availability if isinstance(availability, dict) else {}


@router.put("/availability")
def replace_my_availability(
    availability: dict[str, list[str]],
    teacher: Teacher = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> dict[str, list[str]]:
    """Replace only the signed-in teacher's availability map."""
    working_days = _read_setting(db, "working_days", ["mon", "tue", "wed", "thu", "fri"])
    active_slots = db.scalars(
        select(TimeSlot).where(TimeSlot.is_active.is_(True))
    ).all()
    known_slots = {slot.code for slot in active_slots}
    cleaned: dict[str, list[str]] = {}
    for day, slots in availability.items():
        day_key = day.strip().lower()
        if day_key not in working_days:
            raise HTTPException(status_code=400, detail=f"Unknown working day '{day}'.")
        if not isinstance(slots, list):
            raise HTTPException(status_code=400, detail=f"Availability for '{day}' must be a list of slot codes.")
        seen: set[str] = set()
        cleaned_slots: list[str] = []
        for slot_code in slots:
            if not isinstance(slot_code, str):
                raise HTTPException(status_code=400, detail="Slot codes must be strings.")
            code = slot_code.strip().upper()
            if code not in known_slots:
                raise HTTPException(status_code=400, detail=f"Unknown slot code '{slot_code}'.")
            if code not in seen:
                seen.add(code)
                cleaned_slots.append(code)
        cleaned[day_key] = cleaned_slots
    teacher.availability_json = json.dumps(cleaned)
    mark_schedules_stale(db, f"Teacher '{teacher.name}' availability updated.")
    db.commit()
    return cleaned


@router.get("/sessions/{session_id}/suggestions")
def get_session_suggestions(
    session_id: int,
    teacher: Teacher = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> list[dict]:
    """Return conflict-free day, slot, and room combinations without moving the session."""
    session = db.scalar(
        select(ScheduledSession).where(
            ScheduledSession.id == session_id,
            ScheduledSession.teacher_id == teacher.id,
        )
    )
    if not session:
        raise HTTPException(status_code=404, detail="Scheduled session not found for this teacher.")

    schedule = db.get(Schedule, session.schedule_id)
    if not schedule:
        raise HTTPException(status_code=404, detail="Schedule not found.")

    working_days = _read_setting(db, "working_days", ["mon", "tue", "wed", "thu", "fri"])
    try:
        availability = json.loads(teacher.availability_json or "{}")
    except json.JSONDecodeError:
        availability = {}
    if not isinstance(availability, dict):
        availability = {}

    slots = db.scalars(
        select(TimeSlot).where(TimeSlot.is_active.is_(True)).order_by(TimeSlot.sort_order)
    ).all()
    rooms = db.scalars(
        select(Room).where(
            Room.is_active.is_(True),
            Room.room_type == session.room_type,
            Room.capacity >= session.student_count,
        ).order_by(Room.name)
    ).all()
    others = db.scalars(
        select(ScheduledSession).where(
            ScheduledSession.schedule_id == schedule.id,
            ScheduledSession.id != session_id,
        )
    ).all()

    def minutes(value: str) -> int:
        hour, minute = value.split(":")
        return int(hour) * 60 + int(minute)

    my_sections = {
        link.section_name
        for link in session.section_links
    } or {
        part.strip()
        for part in session.section_label.split("&")
        if part.strip()
    }
    suggestions: list[dict] = []
    for day in working_days:
        available_codes = availability.get(day)
        if available_codes is not None and not isinstance(available_codes, list):
            available_codes = None
        for slot in slots:
            if available_codes is not None and slot.code not in available_codes:
                continue
            start = minutes(slot.start_time)
            end = minutes(slot.end_time)
            for room in rooms:
                clashes = False
                for other in others:
                    if other.day != day:
                        continue
                    other_start = minutes(other.start_time)
                    other_end = minutes(other.end_time)
                    if not (start < other_end and other_start < end):
                        continue
                    if other.room_name == room.name:
                        clashes = True
                        break
                    if other.teacher_name == session.teacher_name and session.teacher_name != "TBA":
                        clashes = True
                        break
                    other_sections = {
                        link.section_name
                        for link in other.section_links
                    } or {
                        part.strip()
                        for part in other.section_label.split("&")
                        if part.strip()
                    }
                    if other.year == session.year and my_sections & other_sections:
                        clashes = True
                        break
                if not clashes:
                    suggestions.append(
                        {
                            "day": day,
                            "slot_id": slot.id,
                            "slot_code": slot.code,
                            "slot_label": slot.label,
                            "room_id": room.id,
                            "room_name": room.name,
                        }
                    )
    return suggestions


@router.get("/week", response_model=TeacherWeekResponse)
def get_teacher_week(
    teacher: Teacher = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> TeacherWeekResponse:
    """Return only the current teacher's sessions in the published schedule."""
    working_days = _read_setting(db, "working_days", ["mon", "tue", "wed", "thu", "fri"])
    lunch_window = _read_setting(
        db, "lunch_window", {"start": "12:00", "end": "13:30", "label": "Lunch Break"}
    )
    slots = db.scalars(select(TimeSlot).where(TimeSlot.is_active.is_(True)).order_by(TimeSlot.sort_order)).all()
    rooms = db.scalars(select(Room).where(Room.is_active.is_(True)).order_by(Room.name)).all()
    published = db.scalar(
        select(Schedule)
        .where(Schedule.status == "published")
        .order_by(Schedule.updated_at.desc(), Schedule.id.desc())
        .limit(1)
    )
    result = {
        "working_days": working_days,
        "lunch_window": lunch_window,
        "time_slots": [TimeSlotSummary.model_validate(slot, from_attributes=True) for slot in slots],
        "rooms": [_room_out(room) for room in rooms],
    }
    if not published:
        return TeacherWeekResponse(found=False, **result)
    sessions = db.scalars(
        select(ScheduledSession).where(
            ScheduledSession.schedule_id == published.id,
            ScheduledSession.teacher_id == teacher.id,
        )
    ).all()
    return TeacherWeekResponse(
        found=True,
        schedule_id=published.id,
        name=published.name,
        academic_year=published.academic_year,
        semester=published.semester,
        sessions=[_session_out(session) for session in sessions],
        **result,
    )


@router.post("/change-requests", response_model=ChangeRequestOut, status_code=status.HTTP_201_CREATED)
def create_change_request(
    payload: ChangeRequestCreate,
    teacher: Teacher = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> ChangeRequestOut:
    """Create a pending request without modifying its published session."""
    published = db.scalar(
        select(Schedule)
        .where(Schedule.status == "published")
        .order_by(Schedule.updated_at.desc(), Schedule.id.desc())
        .limit(1)
    )
    session = db.scalar(
        select(ScheduledSession).where(
            ScheduledSession.id == payload.session_id,
            ScheduledSession.teacher_id == teacher.id,
            ScheduledSession.schedule_id == published.id if published else False,
        )
    )
    if not session:
        raise HTTPException(status_code=404, detail="Published session not found for this teacher.")
    if payload.request_type != "cancel":
        working_days = _read_setting(db, "working_days", ["mon", "tue", "wed", "thu", "fri"])
        if payload.target_day not in working_days:
            raise HTTPException(status_code=400, detail="Target day is not an available working day.")
        if not db.scalar(
            select(TimeSlot).where(TimeSlot.id == payload.target_time_slot_id, TimeSlot.is_active.is_(True))
        ):
            raise HTTPException(status_code=400, detail="Target time slot is not active.")
        if not db.scalar(select(Room).where(Room.id == payload.target_room_id, Room.is_active.is_(True))):
            raise HTTPException(status_code=400, detail="Target room is not active.")
    request = ChangeRequest(
        teacher_id=teacher.id,
        session_id=session.id,
        request_type=payload.request_type,
        reason=payload.reason.strip(),
        target_day=payload.target_day,
        target_time_slot_id=payload.target_time_slot_id,
        target_room_id=payload.target_room_id,
        status="pending",
    )
    db.add(request)
    db.commit()
    db.refresh(request)
    return ChangeRequestOut.model_validate(request, from_attributes=True)


@router.get("/change-requests", response_model=list[ChangeRequestOut])
def list_change_requests(
    teacher: Teacher = Depends(require_teacher),
    db: Session = Depends(get_db),
) -> list[ChangeRequestOut]:
    """List only requests belonging to the authenticated teacher."""
    requests = db.scalars(
        select(ChangeRequest)
        .where(ChangeRequest.teacher_id == teacher.id)
        .order_by(ChangeRequest.created_at.desc(), ChangeRequest.id.desc())
    ).all()
    return [ChangeRequestOut.model_validate(request, from_attributes=True) for request in requests]
