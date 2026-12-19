"""Spreadsheet import and export endpoints for rooms, teachers, sections, and schedules."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.models import (
    AdminAccount,
    Course,
    Room,
    Schedule,
    ScheduledSession,
    ScheduledSessionSection,
    Section,
    Teacher,
    TimeSlot,
)
from app.routers.rooms import ensure_room_type
from app.security import require_admin
from app.services.schedule_state import mark_schedules_stale
from app.services.spreadsheet_service import SCHEMAS, SpreadsheetParseResult, export_spreadsheet, parse_spreadsheet

router = APIRouter(prefix="/api", tags=["spreadsheets"])


def _read_file(content: bytes, filename: str | None, kind: str) -> SpreadsheetParseResult:
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    try:
        return parse_spreadsheet(content, filename or "", kind)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _response_payload(parsed: SpreadsheetParseResult) -> dict[str, Any]:
    return {
        "total_rows": parsed.total_rows,
        "valid_rows_count": len(parsed.rows),
        "error_count": len(parsed.errors),
        "errors": parsed.errors,
        "rows": [{key: value for key, value in row.items() if key != "_row_number"} for row in parsed.rows],
    }


def _finish_import(parsed: SpreadsheetParseResult, imported: int, updated: int) -> dict[str, Any]:
    return {
        "total_rows": parsed.total_rows,
        "imported_count": imported,
        "updated_count": updated,
        "skipped_count": parsed.total_rows - imported - updated,
        "error_count": len(parsed.errors),
        "errors": parsed.errors,
    }


def _key(value: str | None) -> str:
    return (value or "").strip().casefold()


def _save_rooms(db: Session, rows: list[dict[str, Any]]) -> tuple[int, int]:
    existing = {_key(room.name): room for room in db.scalars(select(Room)).all()}
    imported = updated = 0
    for row in rows:
        name = row["Name"].strip()
        room = existing.get(_key(name))
        if room:
            room.name = name
            room.room_type = ensure_room_type(db, row["Room Type"])
            room.capacity = row["Capacity"]
            room.is_active = row["Active"]
            room.notes = row["Notes"]
            updated += 1
        else:
            room = Room(
                name=name,
                room_type=ensure_room_type(db, row["Room Type"]),
                capacity=row["Capacity"],
                is_active=row["Active"],
                is_preset=False,
                notes=row["Notes"],
            )
            db.add(room)
            existing[_key(name)] = room
            imported += 1
    if rows:
        mark_schedules_stale(db, "Rooms imported from spreadsheet.")
    return imported, updated


def _save_teachers(db: Session, rows: list[dict[str, Any]]) -> tuple[int, int]:
    existing = {_key(teacher.name): teacher for teacher in db.scalars(select(Teacher)).all()}
    imported = updated = 0
    for row in rows:
        name = row["Name"].strip()
        teacher = existing.get(_key(name))
        if teacher:
            teacher.name = name
            teacher.email = row["Email"]
            teacher.max_hours_per_day = row["Max Hours Per Day"]
            teacher.availability_json = json.dumps(row["Availability"])
            teacher.is_active = row["Active"]
            teacher.notes = row["Notes"]
            updated += 1
        else:
            teacher = Teacher(
                name=name,
                email=row["Email"],
                max_hours_per_day=row["Max Hours Per Day"],
                availability_json=json.dumps(row["Availability"]),
                is_active=row["Active"],
                is_preset=False,
                notes=row["Notes"],
            )
            db.add(teacher)
            existing[_key(name)] = teacher
            imported += 1
    if rows:
        mark_schedules_stale(db, "Teachers imported from spreadsheet.")
    return imported, updated


def _save_sections(db: Session, rows: list[dict[str, Any]]) -> tuple[int, int]:
    sections = db.scalars(select(Section)).all()
    existing = {(section.year, _key(section.name)): section for section in sections}
    next_order: dict[int, int] = {}
    for section in sections:
        next_order[section.year] = max(next_order.get(section.year, 0), section.sort_order)
    imported = updated = 0
    for row in rows:
        year, name = row["Year"], row["Name"].strip()
        section = existing.get((year, _key(name)))
        if section:
            section.name = name
            section.stream = row["Stream"].strip().lower() if row["Stream"] else None
            section.student_count = row["Student Count"]
            section.is_active = row["Active"]
            if row["Sort Order"]:
                section.sort_order = row["Sort Order"]
            updated += 1
        else:
            next_order[year] = max(next_order.get(year, 0), row["Sort Order"])
            if not row["Sort Order"]:
                next_order[year] += 1
            section = Section(
                year=year,
                name=name,
                stream=row["Stream"].strip().lower() if row["Stream"] else None,
                student_count=row["Student Count"],
                is_active=row["Active"],
                sort_order=row["Sort Order"] or next_order[year],
            )
            db.add(section)
            existing[(year, _key(name))] = section
            imported += 1
    if rows:
        mark_schedules_stale(db, "Sections imported from spreadsheet.")
    return imported, updated


def _save_sessions(db: Session, schedule: Schedule, rows: list[dict[str, Any]], parsed: SpreadsheetParseResult) -> tuple[int, int]:
    rows_for_schedule: list[dict[str, Any]] = []
    for row in rows:
        if row["Schedule ID"] != schedule.id:
            parsed.errors.append(
                {
                    "row_number": row["_row_number"],
                    "message": f"Schedule ID must match the target schedule ({schedule.id}).",
                }
            )
        else:
            rows_for_schedule.append(row)

    sessions = db.scalars(
        select(ScheduledSession)
        .where(ScheduledSession.schedule_id == schedule.id)
        .options(selectinload(ScheduledSession.section_links))
    ).all()
    existing = {
        (
            _key(session.course_code),
            _key(session.section_label),
            _key(session.day),
            _key(session.slot_code),
        ): session
        for session in sessions
    }
    rooms = {_key(room.name): room for room in db.scalars(select(Room)).all()}
    teachers = {_key(teacher.name): teacher for teacher in db.scalars(select(Teacher)).all()}
    slots = {_key(slot.code): slot for slot in db.scalars(select(TimeSlot)).all()}
    courses = db.scalars(select(Course).where(Course.semester == schedule.semester)).all()
    courses_by_key = {(course.year, _key(course.code)): course for course in courses}
    sections = {
        (section.year, _key(section.name)): section for section in db.scalars(select(Section)).all()
    }
    imported = updated = 0

    for row in rows_for_schedule:
        course_code = row["Course Code"].strip()
        section_label = row["Section Label"].strip()
        day = row["Day"].strip().lower()
        slot_code = row["Slot Code"].strip()
        key = (_key(course_code), _key(section_label), _key(day), _key(slot_code))
        session = existing.get(key)
        if session is None:
            session = ScheduledSession(
                schedule_id=schedule.id,
                course_code=course_code,
                course_title=row["Course Title"],
                course_color=row["Course Color"],
                room_name=row["Room"],
                room_type=row["Room Type"],
                teacher_name=row["Teacher"] or "TBA",
                slot_code=slot_code,
                slot_label=row["Slot Label"],
                start_time=row["Start Time"],
                end_time=row["End Time"],
                year=row["Section Year"],
                section_label=section_label,
                student_count=row["Student Count"],
                day=day,
                is_locked=row["Locked"],
            )
            db.add(session)
            db.flush()
            existing[key] = session
            imported += 1
        else:
            session.course_code = course_code
            session.course_title = row["Course Title"]
            session.course_color = row["Course Color"]
            session.room_name = row["Room"]
            session.room_type = row["Room Type"]
            session.teacher_name = row["Teacher"] or "TBA"
            session.slot_code = slot_code
            session.slot_label = row["Slot Label"]
            session.start_time = row["Start Time"]
            session.end_time = row["End Time"]
            session.year = row["Section Year"]
            session.section_label = section_label
            session.student_count = row["Student Count"]
            session.day = day
            session.is_locked = row["Locked"]
            session.section_links.clear()
            updated += 1

        course = courses_by_key.get((row["Section Year"], _key(course_code)))
        room = rooms.get(_key(row["Room"]))
        teacher = teachers.get(_key(row["Teacher"]))
        slot = slots.get(_key(slot_code))
        session.course_id = course.id if course else None
        session.room_id = room.id if room else None
        session.teacher_id = teacher.id if teacher else None
        session.time_slot_id = slot.id if slot else None

        section_names = row["Sections"] or [name.strip() for name in section_label.split("&") if name.strip()]
        for section_name in section_names:
            section = sections.get((row["Section Year"], _key(section_name)))
            session.section_links.append(
                ScheduledSessionSection(
                    section_id=section.id if section else None,
                    section_name=section_name,
                    year=row["Section Year"],
                )
            )
    return imported, updated


def _export_response(rows: list[dict[str, Any]], kind: str, file_format: str) -> Response:
    try:
        content = export_spreadsheet(rows, SCHEMAS[kind], file_format)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    media_type = (
        "text/csv; charset=utf-8"
        if file_format == "csv"
        else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{kind}.{file_format}"'},
    )


async def _preview(file: UploadFile, kind: str, schedule_id: int | None = None) -> dict[str, Any]:
    parsed = _read_file(await file.read(), file.filename, kind)
    if schedule_id is not None:
        for row in parsed.rows:
            if row["Schedule ID"] != schedule_id:
                parsed.errors.append(
                    {
                        "row_number": row["_row_number"],
                        "message": f"Schedule ID must match the target schedule ({schedule_id}).",
                    }
                )
        invalid_rows = {error["row_number"] for error in parsed.errors}
        parsed.rows = [row for row in parsed.rows if row["_row_number"] not in invalid_rows]
    return _response_payload(parsed)


async def _import(file: UploadFile, kind: str, db: Session, schedule: Schedule | None = None) -> dict[str, Any]:
    parsed = _read_file(await file.read(), file.filename, kind)
    if kind == "rooms":
        imported, updated = _save_rooms(db, parsed.rows)
    elif kind == "teachers":
        imported, updated = _save_teachers(db, parsed.rows)
    elif kind == "sections":
        imported, updated = _save_sections(db, parsed.rows)
    else:
        if schedule is None:
            raise HTTPException(status_code=404, detail="Schedule not found.")
        imported, updated = _save_sessions(db, schedule, parsed.rows, parsed)
    db.commit()
    return _finish_import(parsed, imported, updated)


@router.get("/rooms/export")
def export_rooms(file_format: str = Query("xlsx", alias="format"), _admin: AdminAccount = Depends(require_admin), db: Session = Depends(get_db)) -> Response:
    rows = [
        {"Name": r.name, "Room Type": r.room_type, "Capacity": r.capacity, "Active": r.is_active, "Notes": r.notes}
        for r in db.scalars(select(Room).order_by(Room.name)).all()
    ]
    return _export_response(rows, "rooms", file_format)


@router.post("/rooms/import/preview")
async def preview_rooms(file: UploadFile = File(...), _admin: AdminAccount = Depends(require_admin)) -> dict[str, Any]:
    return await _preview(file, "rooms")


@router.post("/rooms/import")
async def import_rooms(file: UploadFile = File(...), _admin: AdminAccount = Depends(require_admin), db: Session = Depends(get_db)) -> dict[str, Any]:
    return await _import(file, "rooms", db)


@router.get("/teachers/export")
def export_teachers(file_format: str = Query("xlsx", alias="format"), _admin: AdminAccount = Depends(require_admin), db: Session = Depends(get_db)) -> Response:
    rows = [
        {
            "Name": t.name,
            "Email": t.email,
            "Max Hours Per Day": t.max_hours_per_day,
            "Availability": json.loads(t.availability_json or "{}"),
            "Active": t.is_active,
            "Notes": t.notes,
        }
        for t in db.scalars(select(Teacher).order_by(Teacher.name)).all()
    ]
    return _export_response(rows, "teachers", file_format)


@router.post("/teachers/import/preview")
async def preview_teachers(file: UploadFile = File(...), _admin: AdminAccount = Depends(require_admin)) -> dict[str, Any]:
    return await _preview(file, "teachers")


@router.post("/teachers/import")
async def import_teachers(file: UploadFile = File(...), _admin: AdminAccount = Depends(require_admin), db: Session = Depends(get_db)) -> dict[str, Any]:
    return await _import(file, "teachers", db)


@router.get("/sections/export")
def export_sections(file_format: str = Query("xlsx", alias="format"), _admin: AdminAccount = Depends(require_admin), db: Session = Depends(get_db)) -> Response:
    rows = [
        {
            "Year": s.year,
            "Name": s.name,
            "Stream": s.stream,
            "Student Count": s.student_count,
            "Active": s.is_active,
            "Sort Order": s.sort_order,
        }
        for s in db.scalars(select(Section).order_by(Section.year, Section.sort_order, Section.name)).all()
    ]
    return _export_response(rows, "sections", file_format)


@router.post("/sections/import/preview")
async def preview_sections(file: UploadFile = File(...), _admin: AdminAccount = Depends(require_admin)) -> dict[str, Any]:
    return await _preview(file, "sections")


@router.post("/sections/import")
async def import_sections(file: UploadFile = File(...), _admin: AdminAccount = Depends(require_admin), db: Session = Depends(get_db)) -> dict[str, Any]:
    return await _import(file, "sections", db)


@router.get("/schedules/{schedule_id}/export")
def export_schedule(schedule_id: int, file_format: str = Query("xlsx", alias="format"), _admin: AdminAccount = Depends(require_admin), db: Session = Depends(get_db)) -> Response:
    schedule = db.scalar(
        select(Schedule)
        .where(Schedule.id == schedule_id)
        .options(selectinload(Schedule.sessions).selectinload(ScheduledSession.section_links))
    )
    if not schedule:
        raise HTTPException(status_code=404, detail="Schedule not found.")
    rows = [
        {
            "Schedule ID": schedule.id,
            "Course Code": s.course_code,
            "Course Title": s.course_title,
            "Course Color": s.course_color,
            "Section Year": s.year,
            "Section Label": s.section_label,
            "Sections": [link.section_name for link in s.section_links],
            "Day": s.day,
            "Slot Code": s.slot_code,
            "Slot Label": s.slot_label,
            "Start Time": s.start_time,
            "End Time": s.end_time,
            "Room": s.room_name,
            "Room Type": s.room_type,
            "Teacher": s.teacher_name,
            "Student Count": s.student_count,
            "Locked": s.is_locked,
        }
        for s in schedule.sessions
    ]
    return _export_response(rows, "sessions", file_format)


@router.post("/schedules/{schedule_id}/import/preview")
async def preview_schedule(schedule_id: int, file: UploadFile = File(...), _admin: AdminAccount = Depends(require_admin), db: Session = Depends(get_db)) -> dict[str, Any]:
    if not db.get(Schedule, schedule_id):
        raise HTTPException(status_code=404, detail="Schedule not found.")
    return await _preview(file, "sessions", schedule_id)


@router.post("/schedules/{schedule_id}/import")
async def import_schedule(schedule_id: int, file: UploadFile = File(...), _admin: AdminAccount = Depends(require_admin), db: Session = Depends(get_db)) -> dict[str, Any]:
    schedule = db.get(Schedule, schedule_id)
    if not schedule:
        raise HTTPException(status_code=404, detail="Schedule not found.")
    return await _import(file, "sessions", db, schedule)
