"""Schedule generation, browsing, publishing, locking/manual edits, and A4 PDF export endpoints."""

from __future__ import annotations

import json
import re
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
    Schedule,
    ScheduleSnapshot,
    Section,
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
from app.services.audit_service import record_audit

router = APIRouter(prefix="/api/schedules", tags=["schedules"])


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


class RestoreSnapshotRequest(BaseModel):
    confirm: bool = False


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


def _snapshot_schedule(db: Session, schedule: Schedule, label: str) -> ScheduleSnapshot:
    sessions = db.scalars(
        select(ScheduledSession)
        .where(ScheduledSession.schedule_id == schedule.id)
        .options(selectinload(ScheduledSession.section_links))
        .order_by(ScheduledSession.id)
    ).all()
    payload = []
    for sess in sessions:
        payload.append(
            {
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
                "sections": [
                    {"section_id": link.section_id, "section_name": link.section_name, "year": link.year}
                    for link in sess.section_links
                ],
            }
        )
    snapshot = ScheduleSnapshot(
        schedule_id=schedule.id,
        label=label,
        sessions_json=json.dumps(payload),
    )
    db.add(snapshot)
    db.flush()
    return snapshot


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
    record_audit(
        db,
        _admin.username,
        "generate",
        "schedule",
        saved.id,
        f"Generated schedule '{saved.name}'.",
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
    _snapshot_schedule(db, sched, "Before publish")
    db.query(Schedule).filter(Schedule.status == "published").update({Schedule.status: "draft"})
    sched.status = "published"
    record_audit(db, _admin.username, "publish", "schedule", schedule_id, f"Published schedule '{sched.name}'.")
    db.commit()
    return {"message": f"Schedule '{sched.name}' is now published."}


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

    if room and room.room_type != sess.room_type:
        raise HTTPException(
            status_code=400,
            detail=f"Room '{room.name}' is type '{room.room_type}', expected '{sess.room_type}'.",
        )
    if room and sess.student_count > room.capacity:
        raise HTTPException(
            status_code=400,
            detail=f"Room '{room.name}' capacity ({room.capacity}) is smaller than class size ({sess.student_count}).",
        )

    # Check live clashes against other sessions in the same schedule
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

    clashes = []
    for other in other_sessions:
        if other.day != payload.day:
            continue
        o_st, o_en = _to_min(other.start_time), _to_min(other.end_time)
        if not (ns_st < o_en and o_st < ns_en):
            continue
        if other.room_name == room_name:
            clashes.append(f"Room {room_name} is occupied by {other.course_code} ({other.section_label}).")
        if sess.teacher_name != "TBA" and other.teacher_name == sess.teacher_name:
            clashes.append(f"Teacher {sess.teacher_name} is teaching {other.course_code} ({other.section_label}).")
        other_secs = {link.section_name for link in other.section_links} or {
            p.strip() for p in other.section_label.split("&") if p.strip()
        }
        if other.year == sess.year and (my_secs & other_secs):
            overlap_secs = ", ".join(sorted(my_secs & other_secs))
            clashes.append(f"Year {sess.year} Section {overlap_secs} already has {other.course_code}.")

    if clashes:
        raise HTTPException(status_code=409, detail=" ".join(clashes))

    sched = db.get(Schedule, schedule_id)
    if sched:
        _snapshot_schedule(db, sched, f"Before move of {sess.course_code}")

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

    record_audit(
        db,
        _admin.username,
        "move",
        "session",
        sess.id,
        f"Moved session {sess.course_code} on schedule {schedule_id} to {payload.day} slot {slot.code} room {room_name}.",
    )
    db.commit()
    db.refresh(sess)
    return _session_to_dict(sess)


@router.get("/{schedule_id}/snapshots")
def list_schedule_snapshots(
    schedule_id: int,
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    if not db.get(Schedule, schedule_id):
        raise HTTPException(status_code=404, detail="Schedule not found.")
    snapshots = db.scalars(
        select(ScheduleSnapshot)
        .where(ScheduleSnapshot.schedule_id == schedule_id)
        .order_by(ScheduleSnapshot.created_at.desc(), ScheduleSnapshot.id.desc())
    ).all()
    return [
        {
            "id": item.id,
            "label": item.label,
            "created_at": item.created_at.isoformat() if item.created_at else None,
        }
        for item in snapshots
    ]


@router.post("/{schedule_id}/snapshots/{snapshot_id}/restore")
def restore_schedule_snapshot(
    schedule_id: int,
    snapshot_id: int,
    payload: RestoreSnapshotRequest,
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    schedule = db.get(Schedule, schedule_id)
    if not schedule:
        raise HTTPException(status_code=404, detail="Schedule not found.")
    if schedule.status == "published" and not payload.confirm:
        raise HTTPException(status_code=400, detail="confirm=true is required to restore a published schedule.")
    snapshot = db.scalar(
        select(ScheduleSnapshot).where(
            ScheduleSnapshot.id == snapshot_id,
            ScheduleSnapshot.schedule_id == schedule_id,
        )
    )
    if not snapshot:
        raise HTTPException(status_code=404, detail="Snapshot not found for this schedule.")

    _snapshot_schedule(db, schedule, "Before restore")
    db.query(ScheduledSession).filter(ScheduledSession.schedule_id == schedule_id).delete(
        synchronize_session=False
    )
    db.flush()

    try:
        saved_sessions = json.loads(snapshot.sessions_json)
    except json.JSONDecodeError:
        raise HTTPException(status_code=500, detail="Snapshot data is invalid.")

    for item in saved_sessions:
        session = ScheduledSession(
            schedule_id=schedule_id,
            course_id=item.get("course_id"),
            teacher_id=item.get("teacher_id"),
            room_id=item.get("room_id"),
            time_slot_id=item.get("time_slot_id"),
            day=item["day"],
            is_locked=item["is_locked"],
            course_code=item["course_code"],
            course_title=item["course_title"],
            course_color=item["course_color"],
            room_name=item["room_name"],
            room_type=item["room_type"],
            teacher_name=item["teacher_name"],
            slot_code=item["slot_code"],
            slot_label=item["slot_label"],
            start_time=item["start_time"],
            end_time=item["end_time"],
            year=item["year"],
            section_label=item["section_label"],
            student_count=item["student_count"],
        )
        db.add(session)
        db.flush()
        for section in item.get("sections", []):
            db.add(
                ScheduledSessionSection(
                    session_id=session.id,
                    section_id=section.get("section_id"),
                    section_name=section["section_name"],
                    year=section["year"],
                )
            )

    record_audit(
        db,
        _admin.username,
        "restore",
        "schedule",
        schedule_id,
        f"Restored schedule '{schedule.name}' from snapshot {snapshot_id}.",
    )
    db.commit()
    return {"message": f"Restored snapshot {snapshot_id} onto schedule '{schedule.name}'.", "snapshot_id": snapshot_id}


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
    record_audit(db, _admin.username, "delete", "schedule", schedule_id, f"Deleted schedule '{name}'.")
    db.commit()
    return {"message": f"Deleted schedule '{name}'."}


@router.get("/{schedule_id}/pdf")
def download_schedule_pdf(
    schedule_id: int,
    view: str = "section",
    section_id: int | None = None,
    teacher_id: int | None = None,
    room_id: int | None = None,
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Response:
    """Export any saved schedule view (section, teacher, or room) as an A4 landscape PDF."""
    if view not in ("section", "teacher", "room"):
        raise HTTPException(status_code=400, detail="PDF view must be 'section', 'teacher', or 'room'.")
    ids = {
        "section": section_id,
        "teacher": teacher_id,
        "room": room_id,
    }
    supplied = [name for name, value in ids.items() if value is not None]
    if len(supplied) > 1:
        raise HTTPException(status_code=400, detail="Provide only the id matching the selected PDF view.")
    if supplied and supplied[0] != view:
        raise HTTPException(
            status_code=400,
            detail=f"{supplied[0]}_id cannot be used with the '{view}' view.",
        )

    detail = get_schedule_detail(schedule_id, _admin=_admin, db=db)
    sessions = detail["sessions"]
    entity_title: str | None = None
    entity_subtitle: str | None = None
    filename_name = view

    if section_id is not None:
        section = db.get(Section, section_id)
        if not section:
            raise HTTPException(status_code=404, detail="Section not found.")
        section_name = section.name
        section_sessions = []
        for sess in sessions:
            section_names = sess.get("sections") or [
                part.strip() for part in sess["section_label"].split("&") if part.strip()
            ]
            if sess["year"] == section.year and section_name in section_names:
                section_sessions.append(sess)
        sessions = section_sessions
        entity_title = f"Year {section.year} — Section {section_name}"
        entity_subtitle = f"Cohort Timetable • Year {section.year}"
        filename_name = f"year-{section.year}-section-{section_name}"
    elif teacher_id is not None:
        teacher = db.get(Teacher, teacher_id)
        if not teacher:
            raise HTTPException(status_code=404, detail="Teacher not found.")
        sessions = [sess for sess in sessions if sess.get("teacher_id") == teacher_id]
        entity_title = f"Instructor: {teacher.name}"
        entity_subtitle = "Faculty Teaching Schedule"
        filename_name = teacher.name
    elif room_id is not None:
        room = db.get(Room, room_id)
        if not room:
            raise HTTPException(status_code=404, detail="Room not found.")
        sessions = [sess for sess in sessions if sess.get("room_id") == room_id]
        entity_title = f"Room {room.name}"
        entity_subtitle = f"Room Type: {room.room_type.title()}"
        filename_name = room.name

    pdf_bytes = build_schedule_pdf(
        schedule_name=detail["name"],
        academic_year=detail["academic_year"],
        semester=detail["semester"],
        working_days=detail["working_days"],
        lunch_window=detail["lunch_window"],
        sessions=sessions,
        view=view,
        entity_title=entity_title,
        entity_subtitle=entity_subtitle,
    )
    clean_name = re.sub(r"[^a-z0-9]+", "-", filename_name.lower()).strip("-") or view
    filename = f"schedule_{schedule_id}_{clean_name}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
