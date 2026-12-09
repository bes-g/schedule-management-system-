"""Idempotent database seeding from preset resources, subjects.xlsx, and legacy 2019-2.json."""

from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import DATA_DIR, SEED_XLSX_PATH, settings
from app.models import (
    AdminAccount,
    AppSetting,
    Course,
    CourseAssignment,
    Room,
    RoomType,
    Schedule,
    ScheduledSession,
    ScheduledSessionSection,
    Section,
    Semester,
    Teacher,
    TimeSlot,
    User,
)
from app.security import hash_password
from app.services.excel_service import parse_curriculum_workbook, pick_course_color

LEGACY_SCHEDULE_PATH = DATA_DIR / "2019-2.json"

PRESET_ROOM_TYPES = [
    ("general", "General Classroom", "Standard lecture and tutorial classroom", "#4f46e5"),
    ("drawing", "Drawing Room", "Equipped with drafting/drawing tables", "#0d9488"),
    ("workshop", "Workshop", "Mechanical/engineering workshop facility", "#ea580c"),
    ("computer", "Computer Lab", "Workstations and CAD/programming software", "#0284c7"),
]

PRESET_ROOMS = [
    ("310", "general", 50),
    ("311", "general", 50),
    ("313", "general", 50),
    ("319", "general", 50),
    ("338", "general", 80),
    ("339", "general", 80),
    ("nb011", "general", 80),
    ("320", "drawing", 45),
    ("321", "drawing", 45),
    ("Workshop", "workshop", 45),
    ("Lab-6", "computer", 45),
]

PRESET_TIME_SLOTS = [
    ("M1", "08:00 - 10:20", "morning", "08:00", "10:20", 140, False, True, 1),
    ("M2", "10:30 - 12:00", "morning", "10:30", "12:00", 90, False, True, 2),
    ("M_FULL", "08:00 - 12:00 (Whole Morning)", "morning", "08:00", "12:00", 240, True, True, 3),
    ("A1", "13:30 - 15:50", "afternoon", "13:30", "15:50", 140, False, True, 4),
    ("A2", "16:00 - 17:30", "afternoon", "16:00", "17:30", 90, False, True, 5),
    ("A_FULL", "13:30 - 17:30 (Whole Afternoon)", "afternoon", "13:30", "17:30", 240, True, True, 6),
]

DEFAULT_WORKING_DAYS = ["mon", "tue", "wed", "thu", "fri"]

DEFAULT_LUNCH_WINDOW = {"start": "12:00", "end": "13:30", "label": "Lunch Break"}

DEFAULT_ECTS_MAPPING = {
    "2": {"weekly_hours": 1.5, "blocks": ["short"]},
    "3": {"weekly_hours": 2.33, "blocks": ["long"]},
    "5": {"weekly_hours": 3.83, "blocks": ["long", "short"]},
    "6": {"weekly_hours": 4.67, "blocks": ["long", "long"]},
    "7": {"weekly_hours": 6.17, "blocks": ["long", "long", "short"]},
}

PRESET_SECTIONS = [
    # (year, name, stream, student_count, sort_order)
    (1, "1", None, 38, 1),
    (1, "2", None, 38, 2),
    (2, "1", None, 32, 1),
    (2, "2", None, 23, 2),
    (2, "3", None, 40, 3),
    (3, "1", None, 28, 1),
    (4, "thermal", "thermal", 18, 1),
    (4, "motor", "motor", 16, 2),
    (4, "design", "design", 24, 3),
    (4, "manufacturing", "manufacturing", 15, 4),
    (4, "industrial", "industrial", 14, 5),
    (4, "railway", "railway", 12, 6),
    (5, "design", "design", 35, 1),
    (5, "manufacturing", "manufacturing", 14, 2),
    (5, "thermal", "thermal", 15, 3),
    (5, "industrial", "industrial", 13, 4),
    (5, "motor", "motor", 15, 5),
    (5, "railway", "railway", 10, 6),
]

DEFAULT_TEACHER_AVAILABILITY = {
    day: ["M1", "M2", "M_FULL", "A1", "A2", "A_FULL"]
    for day in ["mon", "tue", "wed", "thu", "fri"]
}


def seed_room_types_and_rooms(db: Session) -> None:
    """Ensure preset room types and preset rooms exist."""
    for slug, display_name, desc, color in PRESET_ROOM_TYPES:
        existing = db.scalar(select(RoomType).where(RoomType.slug == slug))
        if not existing:
            db.add(
                RoomType(
                    slug=slug,
                    display_name=display_name,
                    description=desc,
                    color=color,
                    is_preset=True,
                )
            )
    db.flush()

    for name, rtype, cap in PRESET_ROOMS:
        existing = db.scalar(select(Room).where(Room.name == name))
        if not existing:
            db.add(
                Room(
                    name=name,
                    room_type=rtype,
                    capacity=cap,
                    is_active=True,
                    is_preset=True,
                )
            )


def reset_rooms_to_preset(db: Session) -> None:
    """Restore preset rooms and remove non-preset rooms back to the baseline catalog."""
    db.query(Room).delete()
    db.flush()
    seed_room_types_and_rooms(db)
    db.commit()


def seed_settings_and_slots(db: Session) -> None:
    """Seed configurable time slots and default system settings if absent."""
    if db.scalar(select(TimeSlot.id).limit(1)) is None:
        for code, label, half, start, end, dur, is_ext, active, order in PRESET_TIME_SLOTS:
            db.add(
                TimeSlot(
                    code=code,
                    label=label,
                    half_day=half,
                    start_time=start,
                    end_time=end,
                    duration_minutes=dur,
                    is_extended_exception=is_ext,
                    is_active=active,
                    sort_order=order,
                )
            )

    defaults = {
        "working_days": DEFAULT_WORKING_DAYS,
        "lunch_window": DEFAULT_LUNCH_WINDOW,
        "ects_mapping": DEFAULT_ECTS_MAPPING,
        "academic_config": {
            "academic_year": 2025,
            "semester": 2,
            "auto_combine_sections": True,
        },
        "setup_status": {
            "completed": False,
            "current_step": 1,
        },
    }
    for key, val in defaults.items():
        if db.get(AppSetting, key) is None:
            db.add(AppSetting(key=key, value_json=json.dumps(val)))


def seed_semesters(db: Session) -> None:
    """Insert one active semester from academic_config when the table is empty."""
    existing = db.scalar(select(Semester.id).limit(1))
    if existing is not None:
        return
    year = 2025
    term = 2
    row = db.get(AppSetting, "academic_config")
    if row is not None:
        try:
            loaded = json.loads(row.value_json)
            if isinstance(loaded, dict):
                year = int(loaded.get("academic_year", year))
                term = int(loaded.get("semester", term))
        except (json.JSONDecodeError, TypeError, ValueError):
            year, term = 2025, 2
    db.add(
        Semester(
            name=f"{year}/{year + 1} Semester {term}",
            academic_year=year,
            term=term,
            is_active=True,
        )
    )


def seed_admin_account(db: Session) -> None:
    """Ensure the default admin user exists with a scrypt-hashed password."""
    existing = db.scalar(select(AdminAccount).where(AdminAccount.username == "admin"))
    if not existing:
        existing = AdminAccount(
            username="admin",
            password_hash=hash_password(settings.DEFAULT_ADMIN_PASSWORD),
        )
        db.add(existing)
        db.flush()

    admin_user = db.scalar(select(User).where(User.role == "admin"))
    if admin_user is None:
        db.add(
            User(
                name="Admin",
                email="admin@local",
                password_hash=existing.password_hash,
                role="admin",
                is_active=True,
            )
        )


def seed_sections(db: Session) -> None:
    """Seed default academic year sections and upper-year streams if empty."""
    if db.scalar(select(Section.id).limit(1)) is not None:
        return
    for year, name, stream, count, order in PRESET_SECTIONS:
        db.add(
            Section(
                year=year,
                name=name,
                stream=stream,
                student_count=count,
                is_active=True,
                sort_order=order,
            )
        )
    db.flush()


def seed_curriculum_and_teachers(db: Session, xlsx_path: Path | None = None) -> None:
    """Seed courses, preset teachers, and initial course assignments from subjects.xlsx."""
    if db.scalar(select(Course.id).limit(1)) is not None:
        return

    path = xlsx_path or SEED_XLSX_PATH
    if not path.exists():
        return

    parsed = parse_curriculum_workbook(path)
    teachers_by_name: dict[str, Teacher] = {}
    for t in db.scalars(select(Teacher)).all():
        teachers_by_name[t.name.lower()] = t

    all_sections = db.scalars(select(Section)).all()

    for row in parsed.rows:
        course = Course(
            year=row.year,
            semester=row.semester,
            code=row.code,
            title=row.title,
            ects=row.ects,
            required_room_type=row.required_room_type,
            elective_stream=row.elective_stream,
            allow_extended_block=False,
            color=row.color,
            is_active=True,
        )
        db.add(course)
        db.flush()

        teacher_obj: Teacher | None = None
        if row.teacher_name:
            t_key = row.teacher_name.lower()
            teacher_obj = teachers_by_name.get(t_key)
            if not teacher_obj:
                teacher_obj = Teacher(
                    name=row.teacher_name,
                    max_hours_per_day=6.0,
                    availability_json=json.dumps(DEFAULT_TEACHER_AVAILABILITY),
                    is_preset=True,
                    is_active=True,
                )
                db.add(teacher_obj)
                db.flush()
                teachers_by_name[t_key] = teacher_obj

        if teacher_obj:
            matching_sections = [
                sec
                for sec in all_sections
                if sec.year == course.year
                and (course.elective_stream is None or sec.stream == course.elective_stream)
            ]
            for sec in matching_sections:
                db.add(
                    CourseAssignment(
                        course_id=course.id,
                        section_id=sec.id,
                        teacher_id=teacher_obj.id,
                    )
                )


def seed_legacy_schedule(db: Session, legacy_path: Path | None = None) -> None:
    """Import the legacy 2019-2.json schedule once into Saved Schedules if present."""
    if db.scalar(select(Schedule.id).limit(1)) is not None:
        return

    path = legacy_path or LEGACY_SCHEDULE_PATH
    if not path.exists():
        return

    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return

    by_room = raw.get("byRoom")
    if not isinstance(by_room, dict):
        return

    rooms_by_name = {r.name: r for r in db.scalars(select(Room)).all()}
    courses_by_code = {c.code.lower(): c for c in db.scalars(select(Course)).all()}
    teachers_by_name = {t.name.lower(): t for t in db.scalars(select(Teacher)).all()}
    slots_by_code = {s.code: s for s in db.scalars(select(TimeSlot)).all()}
    sections_by_key = {(s.year, s.name): s for s in db.scalars(select(Section)).all()}

    morning_starts = ["08:00", "08:50", "09:40", "10:30", "11:20"]
    morning_ends = ["08:40", "09:30", "10:20", "11:10", "12:00"]
    afternoon_starts = ["13:30", "14:20", "15:10", "16:00", "16:50"]
    afternoon_ends = ["14:10", "15:00", "15:50", "16:40", "17:30"]

    schedule = Schedule(
        name="2019/2020 Semester 2 (Imported Reference)",
        academic_year=2019,
        semester=2,
        status="draft",
        is_stale=False,
        solver_status="LEGACY_IMPORT",
        solver_time_ms=0,
        diagnostics_json=json.dumps({"note": "Imported from legacy 2019-2.json"}),
        config_snapshot_json=json.dumps(
            {
                "working_days": ["mon", "tue", "wed", "thu", "fri"],
                "lunch_window": DEFAULT_LUNCH_WINDOW,
            }
        ),
    )
    db.add(schedule)
    db.flush()

    for rtype, rooms_dict in by_room.items():
        if not isinstance(rooms_dict, dict):
            continue
        for room_name, days_dict in rooms_dict.items():
            if not isinstance(days_dict, dict):
                continue
            room_obj = rooms_by_name.get(room_name)
            for day, halves in days_dict.items():
                if not isinstance(halves, dict):
                    continue
                for half_name in ("morning", "afternoon"):
                    arr = halves.get(half_name, [])
                    for item in arr:
                        if not isinstance(item, dict):
                            continue
                        subj = item.get("subject") or {}
                        code = " ".join(str(subj.get("code") or "").split())
                        title = " ".join(str(subj.get("title") or "").split())
                        teacher_name = subj.get("teacher") or "TBA"
                        year = int(item.get("batch") or 1)
                        sec_label = str(item.get("section") or "1")
                        start_idx = max(0, min(4, int(item.get("start") or 0)))
                        span = max(1, min(5 - start_idx, int(item.get("ects") or 2)))

                        if half_name == "morning":
                            s_time = morning_starts[start_idx]
                            e_time = morning_ends[start_idx + span - 1]
                            slot_code = "M_FULL" if span >= 4 else ("M1" if start_idx < 2 else "M2")
                        else:
                            s_time = afternoon_starts[start_idx]
                            e_time = afternoon_ends[start_idx + span - 1]
                            slot_code = "A_FULL" if span >= 4 else ("A1" if start_idx < 2 else "A2")

                        slot_obj = slots_by_code.get(slot_code)
                        course_obj = courses_by_code.get(code.lower())
                        teacher_obj = teachers_by_name.get(teacher_name.lower()) if teacher_name != "TBA" else None

                        sess = ScheduledSession(
                            schedule_id=schedule.id,
                            course_id=course_obj.id if course_obj else None,
                            teacher_id=teacher_obj.id if teacher_obj else None,
                            room_id=room_obj.id if room_obj else None,
                            time_slot_id=slot_obj.id if slot_obj else None,
                            day=day,
                            is_locked=False,
                            course_code=code,
                            course_title=title,
                            course_color=course_obj.color if course_obj else pick_course_color(code),
                            room_name=room_name,
                            room_type=rtype,
                            teacher_name=teacher_name,
                            slot_code=slot_code,
                            slot_label=f"{s_time} - {e_time}",
                            start_time=s_time,
                            end_time=e_time,
                            year=year,
                            section_label=sec_label,
                            student_count=0,
                        )
                        db.add(sess)
                        db.flush()

                        parts = [p.strip() for p in sec_label.split("&") if p.strip()]
                        total_studs = 0
                        for part in parts:
                            sec_obj = sections_by_key.get((year, part))
                            if sec_obj:
                                total_studs += sec_obj.student_count
                            db.add(
                                ScheduledSessionSection(
                                    session_id=sess.id,
                                    section_id=sec_obj.id if sec_obj else None,
                                    section_name=part,
                                    year=year,
                                )
                            )
                        sess.student_count = total_studs


def seed_database(db: Session) -> None:
    """Run all idempotent seeders for first-boot setup."""
    seed_admin_account(db)
    seed_room_types_and_rooms(db)
    seed_settings_and_slots(db)
    seed_semesters(db)
    seed_sections(db)
    seed_curriculum_and_teachers(db)
    seed_legacy_schedule(db)
    db.commit()
