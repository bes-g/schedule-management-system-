"""Comprehensive tests for Phases 2-4: CP-SAT invariants, slots, sections, Excel, and PDF."""

from __future__ import annotations

import io
from pathlib import Path

import openpyxl
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.database import Base, create_db_engine, get_db
from app.main import app
from app.models import Course, Room, Schedule, ScheduledSession, Section, Teacher, TimeSlot
from app.services.seed_service import seed_database


@pytest.fixture()
def admin_client(tmp_path: Path):
    db_file = tmp_path / "test_full.db"
    test_engine = create_db_engine(f"sqlite:///{db_file.as_posix()}")
    Base.metadata.create_all(bind=test_engine)
    TestingSessionLocal = sessionmaker(bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False)

    with TestingSessionLocal() as db:
        seed_database(db)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        res = client.post("/api/auth/login", json={"password": settings.DEFAULT_ADMIN_PASSWORD})
        assert res.status_code == 200
        yield client, TestingSessionLocal
    app.dependency_overrides.clear()
    test_engine.dispose()


def _to_min(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def _assert_clash_free(sessions: list[dict], rooms_by_name: dict[str, Room]):
    for i, a in enumerate(sessions):
        # Room type and capacity strictly enforced
        room = rooms_by_name[a["room_name"]]
        assert room.room_type == a["room_type"]
        assert a["student_count"] <= room.capacity

        a_st, a_en = _to_min(a["start_time"]), _to_min(a["end_time"])
        a_secs = set(a["sections"])

        for b in sessions[i + 1 :]:
            if a["day"] != b["day"]:
                continue
            b_st, b_en = _to_min(b["start_time"]), _to_min(b["end_time"])
            overlaps = a_st < b_en and b_st < a_en
            if not overlaps:
                continue

            # No room double-booking
            assert a["room_name"] != b["room_name"], f"Room clash in {a['room_name']} on {a['day']}"

            # No teacher double-booking
            if a["teacher_name"] != "TBA" and b["teacher_name"] != "TBA":
                assert a["teacher_name"] != b["teacher_name"], (
                    f"Teacher clash for {a['teacher_name']} on {a['day']}"
                )

            # No section double-booking (including combined sections!)
            if a["year"] == b["year"]:
                b_secs = set(b["sections"])
                assert not (a_secs & b_secs), (
                    f"Section clash for Year {a['year']} sections {a_secs & b_secs} on {a['day']}"
                )


def test_generate_clash_free_semester2_and_pdf_export(admin_client):
    client, SessionMaker = admin_client

    # Verify legacy 2019-2 schedule was seeded cleanly
    scheds = client.get("/api/schedules").json()
    assert any("2019" in s["name"] for s in scheds)

    # Generate fresh clash-free schedule for Semester 2
    gen_res = client.post(
        "/api/schedules/generate",
        json={
            "academic_year": 2025,
            "semester": 2,
            "name": "Test Sem 2 Schedule",
            "auto_combine_sections": True,
            "publish": True,
        },
    )
    assert gen_res.status_code == 200
    body = gen_res.json()
    assert body["success"] is True, body
    schedule = body["schedule"]
    assert schedule["status"] == "published"
    sessions = schedule["sessions"]
    assert len(sessions) > 30

    with SessionMaker() as db:
        rooms = {r.name: r for r in db.scalars(select(Room)).all()}
    _assert_clash_free(sessions, rooms)

    # Verify combined sections occurred for Year 1 general courses (38 + 38 = 76 <= 80)
    # while Year 1 computer course MEng2091 stayed split (76 > 45 Lab-6)
    y1_math = [s for s in sessions if s["course_code"] == "Math1042"]
    assert y1_math and all("&" in s["section_label"] for s in y1_math)
    y1_comp = [s for s in sessions if s["course_code"] == "MEng2091"]
    assert y1_comp and all("&" not in s["section_label"] for s in y1_comp)

    # Public portal now serves the published schedule
    pub = client.get("/api/public/schedule").json()
    assert pub["found"] is True
    assert len(pub["sessions"]) == len(sessions)

    # PDF exports work for section, teacher, and room views
    sid = schedule["id"]
    for view in ("section", "teacher", "room"):
        pdf = client.get(f"/api/schedules/{sid}/pdf?view={view}")
        assert pdf.status_code == 200
        assert pdf.headers["content-type"] == "application/pdf"
        assert pdf.content.startswith(b"%PDF-")


def test_teacher_double_booking_and_4h_extended_slot_conflict(admin_client):
    client, SessionMaker = admin_client

    # Create a teacher assigned to TWO Year 3 courses AND enable 4h extended block on one
    with SessionMaker() as db:
        y3_sec = db.scalar(select(Section).where(Section.year == 3, Section.name == "1"))
        c1 = db.scalar(select(Course).where(Course.code == "MEng3181"))  # drawing
        c2 = db.scalar(select(Course).where(Course.code == "MEng3162"))  # general
        assert y3_sec and c1 and c2
        c1_id, c2_id, sec_id = c1.id, c2.id, y3_sec.id

    # Mark MEng3181 as allowing extended 4h block
    upd = client.patch(f"/api/courses/{c1_id}", json={"allow_extended_block": True})
    assert upd.status_code == 200

    # Create teacher with only Monday available (can't teach 4h + another morning slot simultaneously!)
    t_res = client.post(
        "/api/teachers",
        json={
            "name": "Prof. Strict",
            "max_hours_per_day": 8.0,
            "availability": {
                "mon": ["M1", "M2", "M_FULL", "A1", "A2"],
                "tue": ["M1", "M2", "A1", "A2"],
                "wed": ["M1", "M2", "A1", "A2"],
                "thu": ["M1", "M2", "A1", "A2"],
                "fri": ["M1", "M2", "A1", "A2"],
            },
            "assignments": [
                {"course_id": c1_id, "section_id": sec_id},
                {"course_id": c2_id, "section_id": sec_id},
            ],
        },
    )
    assert t_res.status_code == 201

    gen = client.post("/api/schedules/generate", json={"academic_year": 2025, "semester": 2}).json()
    assert gen["success"] is True
    sessions = gen["schedule"]["sessions"]
    m_3181 = [s for s in sessions if s["course_code"] == "MEng3181"]
    assert len(m_3181) == 1
    assert m_3181[0]["slot_code"] in ("M_FULL", "A_FULL")

    # Verify MEng3181 (4h) never overlaps with MEng3162 on the same day/half-day
    with SessionMaker() as db:
        rooms = {r.name: r for r in db.scalars(select(Room)).all()}
    _assert_clash_free(sessions, rooms)


def test_capacity_and_drawing_room_infeasibility_diagnostics(admin_client):
    client, SessionMaker = admin_client

    # Deactivate both drawing rooms -> must fail with clear drawing-room diagnostic
    rooms = client.get("/api/rooms").json()["rooms"]
    for rm in rooms:
        if rm["room_type"] == "drawing":
            assert client.patch(f"/api/rooms/{rm['id']}", json={"is_active": False}).status_code == 200

    fail_draw = client.post("/api/schedules/generate", json={"academic_year": 2025, "semester": 2}).json()
    assert fail_draw["success"] is False
    msgs = " ".join(i["message"] for i in fail_draw["issues"]).lower()
    assert "drawing" in msgs

    # Reset rooms back to preset, then make Year 2 Sec 3 = 120 students (exceeds Workshop 45)
    assert client.post("/api/rooms/reset").status_code == 200
    sections = client.get("/api/sections").json()
    y2_s3 = next(s for s in sections if s["year"] == 2 and s["name"] == "3")
    assert client.patch(f"/api/sections/{y2_s3['id']}", json={"student_count": 120}).status_code == 200

    fail_cap = client.post("/api/schedules/generate", json={"academic_year": 2025, "semester": 2}).json()
    assert fail_cap["success"] is False
    cap_msgs = " ".join(i["message"] for i in fail_cap["issues"]).lower()
    assert "120" in cap_msgs or "capacity" in cap_msgs or "exceeds" in cap_msgs


def test_slot_duration_validation_and_section_crud_preserves_saved_schedules(admin_client):
    client, _ = admin_client

    # Normal slot < 90 min or > 180 min must be rejected without explicit exception
    bad_short = client.post(
        "/api/settings/slots",
        json={
            "code": "BAD1",
            "label": "08:00 - 09:00",
            "half_day": "morning",
            "start_time": "08:00",
            "end_time": "09:00",
            "is_extended_exception": False,
        },
    )
    assert bad_short.status_code == 400

    bad_long = client.post(
        "/api/settings/slots",
        json={
            "code": "BAD2",
            "label": "08:00 - 12:00",
            "half_day": "morning",
            "start_time": "08:00",
            "end_time": "12:00",
            "is_extended_exception": False,
        },
    )
    assert bad_long.status_code == 400

    # Generate and save a schedule, then add & delete a section -> saved schedule stays intact and marked stale
    gen = client.post("/api/schedules/generate", json={"academic_year": 2025, "semester": 2}).json()
    assert gen["success"] is True
    sid = gen["schedule_id"]
    orig_count = len(gen["schedule"]["sessions"])

    add_sec = client.post(
        "/api/sections",
        json={"year": 2, "name": "4", "student_count": 25},
    )
    assert add_sec.status_code == 201
    assert add_sec.json()["stale_schedules_count"] >= 1
    new_sec_id = add_sec.json()["section"]["id"]

    reopened = client.get(f"/api/schedules/{sid}").json()
    assert reopened["is_stale"] is True
    assert len(reopened["sessions"]) == orig_count

    del_sec = client.delete(f"/api/sections/{new_sec_id}")
    assert del_sec.status_code == 200
    reopened_after_del = client.get(f"/api/schedules/{sid}").json()
    assert len(reopened_after_del["sessions"]) == orig_count


def test_excel_import_preview_validation_merge_and_export(admin_client):
    client, _ = admin_client

    # Build an Excel file with dirty NBSP, text ECTS, and a duplicate row
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Year", "Semester", "Elective", "code", "Title ", "ECTS", "Label", "Teacher"])
    ws.append([3, 2, None, "\xa0MEng3999 ", "  Smart Manufacturing Systems ", "5\xa0", "computer", "Dr. Ada"])
    ws.append([3, 2, None, "MEng3999", "Duplicate Row", 5, None, None])

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)

    preview = client.post(
        "/api/courses/import/preview",
        files={"file": ("test.xlsx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert preview.status_code == 200
    pdata = preview.json()
    assert pdata["error_count"] == 1  # duplicate row
    assert pdata["warning_count"] >= 2  # NBSP + text ECTS

    # Fix duplicate and commit merge
    wb2 = openpyxl.Workbook()
    ws2 = wb2.active
    ws2.append(["Year", "Semester", "Elective", "code", "Title ", "ECTS", "Label", "Teacher"])
    ws2.append([3, 2, None, "\xa0MEng3999 ", "Smart Manufacturing Systems", "5\xa0", "computer", "Dr. Ada"])
    buf2 = io.BytesIO()
    wb2.save(buf2)

    commit = client.post(
        "/api/courses/import/commit",
        data={"mode": "merge"},
        files={"file": ("clean.xlsx", buf2.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert commit.status_code == 200
    cdata = commit.json()
    assert cdata["imported_count"] == 1
    assert "Dr. Ada" in cdata["created_teachers"]

    # Export Excel downloads valid xlsx containing MEng3999
    exp = client.get("/api/courses/export")
    assert exp.status_code == 200
    wb_out = openpyxl.load_workbook(io.BytesIO(exp.content))
    codes = [r[3] for r in wb_out.active.iter_rows(values_only=True)]
    assert "MEng3999" in codes


def test_semester1_generation_and_legacy_schedule_pdf(admin_client):
    client, SessionMaker = admin_client

    # Verify imported legacy 2019-2 schedule opens and exports A4 PDF across all views
    scheds = client.get("/api/schedules").json()
    legacy = next(s for s in scheds if "2019" in s["name"])
    detail = client.get(f"/api/schedules/{legacy['id']}").json()
    assert len(detail["sessions"]) > 40
    for view in ("section", "teacher", "room"):
        pdf = client.get(f"/api/schedules/{legacy['id']}/pdf?view={view}")
        assert pdf.status_code == 200
        assert pdf.content.startswith(b"%PDF-")
        # A4 landscape mediabox: 841.89 x 595.28
        assert b"841.8898" in pdf.content or b"841.89" in pdf.content

    # Verify Semester 1 also generates a valid clash-free schedule out of the box
    gen1 = client.post(
        "/api/schedules/generate",
        json={"academic_year": 2025, "semester": 1, "name": "Test Sem 1"},
    ).json()
    assert gen1["success"] is True, gen1
    with SessionMaker() as db:
        rooms = {r.name: r for r in db.scalars(select(Room)).all()}
    _assert_clash_free(gen1["schedule"]["sessions"], rooms)


def test_teacher_session_suggestions_are_conflict_free_and_read_only(admin_client):
    client, SessionMaker = admin_client
    with SessionMaker() as db:
        teacher = db.scalar(select(Teacher).order_by(Teacher.id))
        other_teacher = Teacher(name="Suggestion Test Other")
        db.add(other_teacher)
        db.flush()
        slot = db.scalar(select(TimeSlot).where(TimeSlot.code == "M1"))
        room_busy = db.scalar(select(Room).where(Room.name == "310"))
        room_free = db.scalar(select(Room).where(Room.name == "311"))
        assert teacher and slot and room_busy and room_free
        too_small = Room(name="Suggestion Small Room", room_type="general", capacity=10)
        wrong_type = Room(name="Suggestion Wrong Type", room_type="drawing", capacity=100)
        db.add_all([too_small, wrong_type])
        db.flush()
        teacher.availability_json = '{"mon":["M1"],"tue":["M1"],"wed":["M1"]}'
        schedule = Schedule(
            name="Teacher Suggestions",
            academic_year=2025,
            semester=2,
            status="published",
            config_snapshot_json='{"working_days":["mon","tue","wed"]}',
        )
        db.add(schedule)
        db.flush()

        def add_session(
            teacher_id: int,
            teacher_name: str,
            room: Room,
            course_code: str,
            section: str,
        ) -> ScheduledSession:
            session = ScheduledSession(
                schedule_id=schedule.id,
                teacher_id=teacher_id,
                room_id=room.id,
                time_slot_id=slot.id,
                day="mon",
                course_code=course_code,
                course_title=course_code,
                room_name=room.name,
                room_type="general",
                teacher_name=teacher_name,
                slot_code=slot.code,
                slot_label=slot.label,
                start_time=slot.start_time,
                end_time=slot.end_time,
                year=1,
                section_label=section,
                student_count=20,
            )
            db.add(session)
            return session

        target = add_session(teacher.id, teacher.name, room_free, "TARGET", "1")
        busy_room_session = add_session(other_teacher.id, other_teacher.name, room_busy, "BUSY-ROOM", "2")
        busy_room_session.room_name = "Former room name"
        other_teacher_session = add_session(other_teacher.id, other_teacher.name, room_free, "OTHER", "3")
        other_teacher_session.day = "tue"
        teacher_busy_session = add_session(teacher.id, teacher.name, room_busy, "BUSY-TEACHER", "2")
        teacher_busy_session.day = "tue"
        teacher_busy_session.teacher_name = "Former teacher name"
        section_busy_session = add_session(other_teacher.id, other_teacher.name, room_busy, "BUSY-SECTION", "1")
        section_busy_session.day = "wed"
        db.commit()
        target_id = target.id
        other_session_id = other_teacher_session.id
        teacher_busy_id = teacher_busy_session.id
        schedule_id = schedule.id
        original = [
            (s.id, s.day, s.time_slot_id, s.room_id)
            for s in db.scalars(select(ScheduledSession).where(ScheduledSession.schedule_id == schedule_id))
        ]
        teacher_id = teacher.id

    assert client.get("/api/me/sessions").status_code == 401
    assert client.put(
        f"/api/teachers/{teacher_id}/password",
        json={"password": "teacher-pass"},
    ).status_code == 200
    login = client.post(
        "/api/auth/teacher/login",
        json={"name": teacher.name, "password": "teacher-pass"},
    )
    assert login.status_code == 200
    assert client.get("/api/auth/me").json()["authenticated"] is True

    sessions = client.get("/api/me/sessions")
    assert sessions.status_code == 200
    assert {item["id"] for item in sessions.json()} == {target_id, teacher_busy_id}
    response = client.get(f"/api/me/sessions/{target_id}/suggestions")
    assert response.status_code == 200
    suggestions = response.json()
    assert suggestions
    assert all(item["day"] == "mon" and item["slot_code"] == "M1" for item in suggestions)
    suggested_rooms = {item["room_name"] for item in suggestions}
    assert "310" not in suggested_rooms
    assert "311" in suggested_rooms
    assert "Suggestion Small Room" not in suggested_rooms
    assert "Suggestion Wrong Type" not in suggested_rooms
    assert client.get(f"/api/me/sessions/{other_session_id}/suggestions").status_code == 404

    with SessionMaker() as db:
        after_suggestions = [
            (s.id, s.day, s.time_slot_id, s.room_id)
            for s in db.scalars(
                select(ScheduledSession)
                .where(ScheduledSession.schedule_id == schedule_id)
                .order_by(ScheduledSession.id)
            )
        ]
    assert sorted(after_suggestions) == sorted(original)

    with SessionMaker() as db:
        schedule = db.get(Schedule, schedule_id)
        other_teacher = db.scalar(select(Teacher).where(Teacher.name == "Suggestion Test Other"))
        target_room_names = {s["room_name"] for s in suggestions}
        free_rooms = db.scalars(
            select(Room).where(
                Room.is_active.is_(True),
                Room.room_type == "general",
                Room.capacity >= 20,
            )
        ).all()
        assert schedule and other_teacher
        for room in free_rooms:
            if room.name not in target_room_names or room.name == "310":
                continue
            db.add(
                ScheduledSession(
                    schedule_id=schedule_id,
                    teacher_id=other_teacher.id,
                    room_id=room.id,
                    time_slot_id=slot.id,
                    day="mon",
                    course_code=f"BLOCK-{room.id}",
                    course_title="Busy room",
                    room_name=room.name,
                    room_type=room.room_type,
                    teacher_name=other_teacher.name,
                    slot_code=slot.code,
                    slot_label=slot.label,
                    start_time=slot.start_time,
                    end_time=slot.end_time,
                    year=1,
                    section_label=f"Busy {room.id}",
                    student_count=20,
                )
            )
        db.commit()
        expected_after_blocking = [
            (s.id, s.day, s.time_slot_id, s.room_id)
            for s in db.scalars(
                select(ScheduledSession)
                .where(ScheduledSession.schedule_id == schedule_id)
                .order_by(ScheduledSession.id)
            )
        ]
    assert client.get(f"/api/me/sessions/{target_id}/suggestions").json() == []

    with SessionMaker() as db:
        current = [
            (s.id, s.day, s.time_slot_id, s.room_id)
            for s in db.scalars(
                select(ScheduledSession)
                .where(ScheduledSession.schedule_id == schedule_id)
                .order_by(ScheduledSession.id)
            )
        ]
    assert sorted(current) == sorted(expected_after_blocking)
    assert client.post("/api/auth/teacher/logout").status_code == 200
    assert client.get("/api/auth/teacher/me").json()["authenticated"] is False
    assert client.get("/api/auth/me").json()["authenticated"] is True
