"""Schedule generation, browsing, publishing, locking/manual edits, and A4 PDF export endpoints."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.models import (
    AdminAccount,
    AppSetting,
    Room,
    RoomType,
    Schedule,
    ScheduledSession,
    ScheduledSessionSection,
    Teacher,
    TimeSlot,
)
from app.security import require_admin
from app.services.optimizer_service import (
    LockedPlacement,
    optimize_timetable,
    persist_generated_schedule,
)
from app.services.pdf_service import build_schedule_pdf
from app.services.seed_service import DEFAULT_LUNCH_WINDOW, DEFAULT_WORKING_DAYS

router = APIRouter(prefix="/api/schedules", tags=["schedules"])


class EmptyDraftRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=160)
    academic_year: int = Field(..., ge=2000, le=2100)
    semester: int = Field(..., ge=1, le=2)


class GenerateScheduleRequest(BaseModel):
    academic_year: int = Field(default=2025, ge=2000, le=2100)
    semester: int = Field(default=2, ge=1, le=2)
    name: str | None = None
    auto_combine_sections: bool | None = None
    allow_global_extended: bool = False
    publish: bool = False
    lock_from_schedule_id: int | None = None
    time_limit_seconds: float = Field(default=5.0, ge=2.0, le=60.0)


class SessionMoveRequest(BaseModel):
    day: str
    slot_id: int
    room_id: int | None = None
    is_locked: bool | None = None


_SPECIALIZED_ROOM_SLUGS = {"workshop", "computer", "drawing"}
_SPECIALIZED_ROOM_WORDS = ("lab", "workshop", "cad")
_CLIENT_ERROR_CODES = {"over_capacity", "room_type_mismatch"}


def _conflict(code: str, message: str) -> dict[str, str]:
    return {"code": code, "message": message}


def _is_specialized_room_type(slug: str, display_name: str | None) -> bool:
    """Lab, workshop, and CAD rooms cannot be replaced by another type."""
    if slug in _SPECIALIZED_ROOM_SLUGS:
        return True
    haystack = f"{slug} {display_name or ''}".lower()
    return any(word in haystack for word in _SPECIALIZED_ROOM_WORDS)


def _room_type_message(room: Room, required: str, display_name: str | None) -> str:
    if _is_specialized_room_type(required, display_name):
        return (
            f"This class requires a {required} room and cannot use {room.name}, "
            f"which is a {room.room_type} room."
        )
    return f"Room '{room.name}' is type '{room.room_type}', but this class requires '{required}'."


def _teacher_slot_allowed(teacher: Teacher, day: str, slot_code: str) -> bool:
    """Match the solver: an empty availability map allows every slot."""
    try:
        raw = json.loads(teacher.availability_json or "{}")
    except json.JSONDecodeError:
        raw = {}
    if not isinstance(raw, dict) or not raw:
        return True
    allowed = raw.get(day, [])
    if not isinstance(allowed, list):
        return False
    return slot_code in allowed


def _read_setting(db: Session, key: str, fallback: Any) -> Any:
    row = db.get(AppSetting, key)
    if not row:
        return fallback
    try:
        return json.loads(row.value_json)
    except json.JSONDecodeError:
        return fallback


def _session_to_dict(sess: ScheduledSession) -> dict[str, Any]:
    return {
        "id": sess.id,
        "course_id": sess.course_id,
        "teacher_id": sess.teacher_id,
        "room_id": sess.room_id,
        "time_slot_id": sess.time_slot_id,
        "day": sess.day,
        "is_locked": sess.is_locked,
        "course_code": sess.course_code,
        "course_title": sess.course_title,
        "course_color": sess.course_color,
        "room_name": sess.room_name,
        "room_type": sess.room_type,
        "teacher_name": sess.teacher_name,
        "slot_code": sess.slot_code,
        "slot_label": sess.slot_label,
        "start_time": sess.start_time,
        "end_time": sess.end_time,
        "year": sess.year,
        "section_label": sess.section_label,
        "student_count": sess.student_count,
        "sections": [link.section_name for link in sess.section_links] or [
            p.strip() for p in sess.section_label.split("&") if p.strip()
        ],
    }


def _schedule_summary_dict(s: Schedule) -> dict[str, Any]:
    return {
        "id": s.id,
        "name": s.name,
        "academic_year": s.academic_year,
        "semester": s.semester,
        "status": s.status,
        "is_stale": s.is_stale,
        "stale_reason": s.stale_reason,
        "solver_status": s.solver_status,
        "solver_time_ms": s.solver_time_ms,
        "session_count": len(s.sessions),
        "created_at": s.created_at.isoformat() if s.created_at else None,
        "updated_at": s.updated_at.isoformat() if s.updated_at else None,
    }


@router.get("")
def list_schedules(
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """List all saved schedules ordered newest first."""
    schedules = db.scalars(
        select(Schedule)
        .options(selectinload(Schedule.sessions))
        .order_by(Schedule.updated_at.desc(), Schedule.id.desc())
    ).all()
    return [_schedule_summary_dict(s) for s in schedules]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_empty_draft(
    payload: EmptyDraftRequest,
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Create a named draft schedule with no sessions."""
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Schedule name is required.")

    working_days = _read_setting(db, "working_days", DEFAULT_WORKING_DAYS)
    lunch_window = _read_setting(db, "lunch_window", DEFAULT_LUNCH_WINDOW)
    sched = Schedule(
        name=name,
        academic_year=payload.academic_year,
        semester=payload.semester,
        status="draft",
        is_stale=False,
        stale_reason=None,
        solver_status="EMPTY",
        solver_time_ms=0,
        diagnostics_json="{}",
        config_snapshot_json=json.dumps({"working_days": working_days, "lunch_window": lunch_window}),
    )
    db.add(sched)
    db.commit()
    db.refresh(sched)
    return _schedule_summary_dict(sched)


@router.post("/generate")
def generate_schedule(
    payload: GenerateScheduleRequest,
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Run the OR-Tools CP-SAT optimizer and persist the generated schedule if feasible."""
    locked_placements: list[LockedPlacement] = []
    if payload.lock_from_schedule_id is not None:
        base_sched = db.scalar(
            select(Schedule)
            .where(Schedule.id == payload.lock_from_schedule_id)
            .options(selectinload(Schedule.sessions).selectinload(ScheduledSession.section_links))
        )
        if base_sched:
            for sess in base_sched.sessions:
                if sess.is_locked and sess.course_id and sess.time_slot_id and sess.room_id:
                    sec_ids = tuple(
                        sorted(link.section_id for link in sess.section_links if link.section_id is not None)
                    )
                    if sec_ids:
                        locked_placements.append(
                            LockedPlacement(
                                course_id=sess.course_id,
                                section_ids=sec_ids,
                                day=sess.day,
                                slot_id=sess.time_slot_id,
                                room_id=sess.room_id,
                            )
                        )

    outcome = optimize_timetable(
        db=db,
        semester=payload.semester,
        academic_year=payload.academic_year,
        auto_combine_override=payload.auto_combine_sections,
        allow_global_extended=payload.allow_global_extended,
        locked_placements=locked_placements or None,
        time_limit_seconds=payload.time_limit_seconds,
    )

    if not outcome.success:
        return {
            "success": False,
            "solver_status": outcome.solver_status,
            "solver_time_ms": outcome.solver_time_ms,
            "issues": [
                {"category": i.category, "message": i.message, "suggestion": i.suggestion}
                for i in outcome.issues
            ],
            "warnings": outcome.warnings,
            "summary": outcome.summary,
        }

    sched_name = (payload.name or "").strip() or (
        f"{payload.academic_year}/{payload.academic_year + 1} Semester {payload.semester}"
    )
    saved = persist_generated_schedule(
        db=db,
        name=sched_name,
        academic_year=payload.academic_year,
        semester=payload.semester,
        outcome=outcome,
        publish=payload.publish,
    )

    # Mark onboarding setup completed once admin generates a valid schedule
    setup_row = db.get(AppSetting, "setup_status")
    if setup_row:
        setup_row.value_json = json.dumps({"completed": True, "current_step": 5})
        db.commit()

    return {
        "success": True,
        "schedule_id": saved.id,
        "solver_status": outcome.solver_status,
        "solver_time_ms": outcome.solver_time_ms,
        "warnings": outcome.warnings,
        "summary": outcome.summary,
        "schedule": get_schedule_detail(saved.id, _admin=_admin, db=db),
    }


@router.get("/{schedule_id}")
def get_schedule_detail(
    schedule_id: int,
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return full details and sessions of a saved schedule."""
    sched = db.scalar(
        select(Schedule)
        .where(Schedule.id == schedule_id)
        .options(selectinload(Schedule.sessions).selectinload(ScheduledSession.section_links))
    )
    if not sched:
        raise HTTPException(status_code=404, detail="Schedule not found.")

    snap = {}
    try:
        snap = json.loads(sched.config_snapshot_json or "{}")
    except json.JSONDecodeError:
        snap = {}

    working_days = snap.get("working_days") or _read_setting(db, "working_days", DEFAULT_WORKING_DAYS)
    lunch_window = snap.get("lunch_window") or _read_setting(db, "lunch_window", DEFAULT_LUNCH_WINDOW)
    slots = db.scalars(select(TimeSlot).where(TimeSlot.is_active.is_(True)).order_by(TimeSlot.sort_order)).all()

    return {
        **_schedule_summary_dict(sched),
        "working_days": working_days,
        "lunch_window": lunch_window,
        "time_slots": [
            {
                "id": sl.id,
                "code": sl.code,
                "label": sl.label,
                "half_day": sl.half_day,
                "start_time": sl.start_time,
                "end_time": sl.end_time,
                "duration_minutes": sl.duration_minutes,
                "is_extended_exception": sl.is_extended_exception,
                "is_active": sl.is_active,
            }
            for sl in slots
        ],
        "sessions": [_session_to_dict(sess) for sess in sched.sessions],
    }


@router.post("/{schedule_id}/publish")
def publish_schedule(
    schedule_id: int,
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Publish a saved schedule to the public Student/Staff portal."""
    sched = db.get(Schedule, schedule_id)
    if not sched:
        raise HTTPException(status_code=404, detail="Schedule not found.")
    db.query(Schedule).filter(Schedule.status == "published").update({Schedule.status: "draft"})
    sched.status = "published"
    db.commit()
    return {"message": f"Schedule '{sched.name}' is now published."}


@router.post("/{schedule_id}/unpublish")
def unpublish_schedule(
    schedule_id: int,
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Remove a published schedule from the public portal without deleting it."""
    sched = db.get(Schedule, schedule_id)
    if not sched:
        raise HTTPException(status_code=404, detail="Schedule not found.")
    if sched.status != "published":
        raise HTTPException(status_code=400, detail="This schedule is not published.")
    sched.status = "draft"
    db.commit()
    return {"message": f"Schedule '{sched.name}' is no longer published."}


@router.patch("/{schedule_id}/sessions/{session_id}")
def update_scheduled_session(
    schedule_id: int,
    session_id: int,
    payload: SessionMoveRequest,
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Move or lock/unlock an individual session with live clash validation."""
    sess = db.scalar(
        select(ScheduledSession)
        .where(ScheduledSession.id == session_id, ScheduledSession.schedule_id == schedule_id)
        .options(selectinload(ScheduledSession.section_links))
    )
    if not sess:
        raise HTTPException(status_code=404, detail="Scheduled session not found.")

    slot = db.get(TimeSlot, payload.slot_id)
    if not slot:
        raise HTTPException(status_code=404, detail="Target time slot not found.")

    room = db.get(Room, payload.room_id) if payload.room_id else (db.get(Room, sess.room_id) if sess.room_id else None)
    room_name = room.name if room else sess.room_name
    room_id = room.id if room else sess.room_id
    conflicts: list[dict[str, str]] = []

    if room and room.room_type != sess.room_type:
        required_type = db.scalar(select(RoomType).where(RoomType.slug == sess.room_type))
        conflicts.append(
            _conflict(
                "room_type_mismatch",
                _room_type_message(
                    room,
                    sess.room_type,
                    required_type.display_name if required_type else None,
                ),
            )
        )
    if room and sess.student_count > room.capacity:
        conflicts.append(
            _conflict(
                "over_capacity",
                (
                    f"Room '{room.name}' capacity ({room.capacity}) is smaller than "
                    f"class size ({sess.student_count})."
                ),
            )
        )

    other_sessions = db.scalars(
        select(ScheduledSession)
        .where(ScheduledSession.schedule_id == schedule_id, ScheduledSession.id != session_id)
        .options(selectinload(ScheduledSession.section_links))
    ).all()

    def _to_min(hhmm: str) -> int:
        h, m = hhmm.split(":")
        return int(h) * 60 + int(m)

    ns_st, ns_en = _to_min(slot.start_time), _to_min(slot.end_time)
    my_secs = {link.section_name for link in sess.section_links} or {
        p.strip() for p in sess.section_label.split("&") if p.strip()
    }

    for other in other_sessions:
        if other.day != payload.day:
            continue
        o_st, o_en = _to_min(other.start_time), _to_min(other.end_time)
        if not (ns_st < o_en and o_st < ns_en):
            continue
        if other.room_name == room_name:
            conflicts.append(
                _conflict(
                    "room_busy",
                    f"Room {room_name} is occupied by {other.course_code} ({other.section_label}).",
                )
            )
        if sess.teacher_name != "TBA" and other.teacher_name == sess.teacher_name:
            conflicts.append(
                _conflict(
                    "instructor_busy",
                    f"Teacher {sess.teacher_name} is teaching {other.course_code} ({other.section_label}).",
                )
            )
        other_secs = {link.section_name for link in other.section_links} or {
            p.strip() for p in other.section_label.split("&") if p.strip()
        }
        if other.year == sess.year and (my_secs & other_secs):
            overlap_secs = ", ".join(sorted(my_secs & other_secs))
            conflicts.append(
                _conflict(
                    "section_clash",
                    f"Year {sess.year} Section {overlap_secs} already has {other.course_code}.",
                )
            )

    teacher = db.get(Teacher, sess.teacher_id) if sess.teacher_id and sess.teacher_name != "TBA" else None
    if teacher is not None and not _teacher_slot_allowed(teacher, payload.day, slot.code):
        conflicts.append(
            _conflict(
                "outside_availability",
                f"Teacher {sess.teacher_name} is not available on {payload.day} for {slot.code}.",
            )
        )

    if conflicts:
        status_code = 400 if any(item["code"] in _CLIENT_ERROR_CODES for item in conflicts) else 409
        raise HTTPException(status_code=status_code, detail={"conflicts": conflicts})

    sess.day = payload.day
    sess.time_slot_id = slot.id
    sess.slot_code = slot.code
    sess.slot_label = slot.label
    sess.start_time = slot.start_time
    sess.end_time = slot.end_time
    if room:
        sess.room_id = room_id
        sess.room_name = room_name
    if payload.is_locked is not None:
        sess.is_locked = payload.is_locked

    db.commit()
    db.refresh(sess)
    return _session_to_dict(sess)


@router.delete("/{schedule_id}")
def delete_schedule(
    schedule_id: int,
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Delete a saved schedule."""
    sched = db.get(Schedule, schedule_id)
    if not sched:
        raise HTTPException(status_code=404, detail="Schedule not found.")
    name = sched.name
    db.delete(sched)
    db.commit()
    return {"message": f"Deleted schedule '{name}'."}


@router.get("/{schedule_id}/pdf")
def download_schedule_pdf(
    schedule_id: int,
    view: str = "section",
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Response:
    """Export any saved schedule view (section, teacher, or room) as an A4 landscape PDF."""
    if view not in ("section", "teacher", "room"):
        raise HTTPException(status_code=400, detail="PDF view must be 'section', 'teacher', or 'room'.")

    detail = get_schedule_detail(schedule_id, _admin=_admin, db=db)
    pdf_bytes = build_schedule_pdf(
        schedule_name=detail["name"],
        academic_year=detail["academic_year"],
        semester=detail["semester"],
        working_days=detail["working_days"],
        lunch_window=detail["lunch_window"],
        sessions=detail["sessions"],
        view=view,
    )
    filename = f"schedule_{schedule_id}_{view}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
