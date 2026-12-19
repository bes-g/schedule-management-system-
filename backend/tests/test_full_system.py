"""Comprehensive tests for Phases 2-4: CP-SAT invariants, slots, sections, Excel, and PDF."""

from __future__ import annotations

import csv
import io
import json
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

    first_session = sessions[0]
    if first_session["sections"]:
        section_name = first_session["sections"][0]
        with SessionMaker() as db:
            section = db.scalar(
                select(Section).where(
                    Section.year == first_session["year"],
                    Section.name == section_name,
                )
            )
        if section:
            single_section = client.get(
                f"/api/schedules/{sid}/pdf",
                params={"view": "section", "section_id": section.id},
            )
            assert single_section.status_code == 200
            assert single_section.content.startswith(b"%PDF-")
            assert "section" in single_section.headers["content-disposition"].lower()

    room_id = first_session["room_id"]
    if room_id:
        with SessionMaker() as db:
            room_name = db.get(Room, room_id).name
        single_room = client.get(
            f"/api/schedules/{sid}/pdf",
            params={"view": "room", "room_id": room_id},
        )
        assert single_room.status_code == 200
        assert single_room.content.startswith(b"%PDF-")
        assert room_name.lower() in single_room.headers["content-disposition"].lower()

    teacher_id = first_session["teacher_id"]
    if teacher_id:
        single_teacher = client.get(
            f"/api/schedules/{sid}/pdf",
            params={"view": "teacher", "teacher_id": teacher_id},
        )
        assert single_teacher.status_code == 200
        assert single_teacher.content.startswith(b"%PDF-")

    mismatch = client.get(
        f"/api/schedules/{sid}/pdf",
        params={"view": "teacher", "room_id": room_id or 1},
    )
    assert mismatch.status_code == 400

    missing = client.get(
        f"/api/schedules/{sid}/pdf",
        params={"view": "room", "room_id": 999999},
    )
    assert missing.status_code == 404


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


def test_announcements_admin_public_and_targeting(admin_client):
    client, SessionMaker = admin_client

    section_id = client.get("/api/sections").json()[0]["id"]
    created_everyone = client.post(
        "/api/announcements",
        json={"title": "Everyone notice", "body": "Visible to the department", "audience": "everyone"},
    )
    assert created_everyone.status_code == 201

    created_admin = client.post(
        "/api/announcements",
        json={"title": "Admin note", "body": "Admin only", "audience": "admin"},
    )
    assert created_admin.status_code == 201

    created_public = client.post(
        "/api/announcements",
        json={"title": "Public notice", "body": "Public portal", "audience": "public"},
    )
    assert created_public.status_code == 201

    created_year = client.post(
        "/api/announcements",
        json={"title": "Year 2 notice", "body": "Year audience", "audience": "year", "year": 2},
    )
    assert created_year.status_code == 201

    created_section = client.post(
        "/api/announcements",
        json={
            "title": "Section notice",
            "body": "Section audience",
            "audience": "section",
            "section_id": section_id,
        },
    )
    assert created_section.status_code == 201

    admin_mine = client.get("/api/announcements/mine").json()
    admin_titles = {item["title"] for item in admin_mine}
    assert "Everyone notice" in admin_titles
    assert "Admin note" in admin_titles
    assert "Public notice" not in admin_titles

    public_mine = TestClient(app)
    public_mine.cookies.clear()
    public_rows = public_mine.get("/api/announcements/mine").json()
    public_titles = {item["title"] for item in public_rows}
    assert "Everyone notice" in public_titles
    assert "Public notice" in public_titles
    assert "Admin note" not in public_titles

    year_rows = public_mine.get("/api/announcements/mine", params={"year": 2}).json()
    assert "Year 2 notice" in {item["title"] for item in year_rows}
    section_rows = public_mine.get(
        "/api/announcements/mine",
        params={"section_id": section_id},
    ).json()
    assert "Section notice" in {item["title"] for item in section_rows}

    bad_title = client.post(
        "/api/announcements",
        json={"title": "   ", "body": "No title", "audience": "everyone"},
    )
    assert bad_title.status_code == 400

    delete_id = created_admin.json()["id"]
    deleted = client.delete(f"/api/announcements/{delete_id}")
    assert deleted.status_code == 200
    remaining = client.get("/api/announcements").json()
    assert all(item["id"] != delete_id for item in remaining)


def test_teacher_can_replace_only_own_availability(admin_client):
    client, SessionMaker = admin_client
    with SessionMaker() as db:
        teachers = db.scalars(select(Teacher).order_by(Teacher.id)).all()
        assert len(teachers) >= 2
        teacher_a = teachers[0]
        teacher_b = teachers[1]
        teacher_a_id, teacher_a_name = teacher_a.id, teacher_a.name
        teacher_b_id = teacher_b.id
        teacher_b_availability_before = teacher_b.availability_json
    assert client.put(
        f"/api/teachers/{teacher_a_id}/password",
        json={"password": "teacher-pass"},
    ).status_code == 200

    login = client.post(
        "/api/auth/teacher-login",
        json={"teacher_name": teacher_a_name, "password": "teacher-pass"},
    )
    assert login.status_code == 200
    initial = client.get("/api/me/availability")
    assert initial.status_code == 200

    saved = client.put(
        "/api/me/availability",
        json={"mon": ["M1", "M2"], "tue": []},
    )
    assert saved.status_code == 200
    assert saved.json()["mon"] == ["M1", "M2"]
    assert client.get("/api/me/availability").json()["mon"] == ["M1", "M2"]

    unknown = client.put(
        "/api/me/availability",
        json={"mon": ["NOT_A_SLOT"]},
    )
    assert unknown.status_code == 400

    with SessionMaker() as db:
        teacher_a_after = db.get(Teacher, teacher_a_id)
        teacher_b_after = db.get(Teacher, teacher_b_id)
        assert json.loads(teacher_a_after.availability_json)["mon"] == ["M1", "M2"]
        assert teacher_b_after.availability_json == teacher_b_availability_before


def test_teacher_session_suggestions_are_read_only_and_private(admin_client):
    client, SessionMaker = admin_client
    with SessionMaker() as db:
        teachers = db.scalars(select(Teacher).order_by(Teacher.id)).all()
        teacher_a, teacher_b = teachers[0], teachers[1]
        room = db.scalar(select(Room).where(Room.is_active.is_(True)).order_by(Room.id))
        slot = db.scalar(select(TimeSlot).where(TimeSlot.is_active.is_(True)).order_by(TimeSlot.id))
        schedule = Schedule(name="Suggestion test", academic_year=2025, semester=2, status="published")
        db.add(schedule)
        db.flush()
        own_session = ScheduledSession(
            schedule_id=schedule.id,
            teacher_id=teacher_a.id,
            room_id=room.id,
            time_slot_id=slot.id,
            day="mon",
            course_code="SUG1",
            course_title="Suggestion Course",
            course_color="#123456",
            room_name=room.name,
            room_type=room.room_type,
            teacher_name=teacher_a.name,
            slot_code=slot.code,
            slot_label=slot.label,
            start_time=slot.start_time,
            end_time=slot.end_time,
            year=1,
            section_label="1",
            student_count=10,
        )
        other_session = ScheduledSession(
            schedule_id=schedule.id,
            teacher_id=teacher_b.id,
            room_id=room.id,
            time_slot_id=slot.id,
            day="mon",
            course_code="SUG2",
            course_title="Other Course",
            course_color="#654321",
            room_name=room.name,
            room_type=room.room_type,
            teacher_name=teacher_b.name,
            slot_code=slot.code,
            slot_label=slot.label,
            start_time=slot.start_time,
            end_time=slot.end_time,
            year=2,
            section_label="1",
            student_count=10,
        )
        db.add_all([own_session, other_session])
        db.flush()
        db.commit()
        own_id = own_session.id
        other_id = other_session.id
        teacher_a_id, teacher_a_name = teacher_a.id, teacher_a.name
    assert client.put(
        f"/api/teachers/{teacher_a_id}/password",
        json={"password": "teacher-pass"},
    ).status_code == 200
    assert client.post(
        "/api/auth/teacher-login",
        json={"teacher_name": teacher_a_name, "password": "teacher-pass"},
    ).status_code == 200

    own_before = client.get(f"/api/schedules").json()
    suggestions = client.get(f"/api/me/sessions/{own_id}/suggestions")
    assert suggestions.status_code == 200
    assert isinstance(suggestions.json(), list)
    assert client.get(f"/api/me/sessions/{other_id}/suggestions").status_code == 404
    assert len(client.get("/api/schedules").json()) == len(own_before)


def test_schedule_snapshots_restore_and_published_confirm(admin_client):
    client, _ = admin_client
    schedule = client.get("/api/schedules").json()[0]
    schedule_id = schedule["id"]
    detail = client.get(f"/api/schedules/{schedule_id}").json()
    assert detail["sessions"]
    session = detail["sessions"][0]

    moved = client.patch(
        f"/api/schedules/{schedule_id}/sessions/{session['id']}",
        json={
            "day": session["day"],
            "slot_id": session["time_slot_id"],
            "room_id": session["room_id"],
        },
    )
    assert moved.status_code == 200

    snapshots = client.get(f"/api/schedules/{schedule_id}/snapshots").json()
    assert snapshots
    snapshot_id = snapshots[0]["id"]
    restored = client.post(
        f"/api/schedules/{schedule_id}/snapshots/{snapshot_id}/restore",
        json={"confirm": False},
    )
    assert restored.status_code == 200

    published = client.post(f"/api/schedules/{schedule_id}/publish")
    assert published.status_code == 200
    after_publish = client.get(f"/api/schedules/{schedule_id}/snapshots").json()
    assert after_publish
    blocked = client.post(
        f"/api/schedules/{schedule_id}/snapshots/{after_publish[0]['id']}/restore",
        json={"confirm": False},
    )
    assert blocked.status_code == 400
    allowed = client.post(
        f"/api/schedules/{schedule_id}/snapshots/{after_publish[0]['id']}/restore",
        json={"confirm": True},
    )
    assert allowed.status_code == 200


def test_audit_logs_successful_mutations_and_filters(admin_client):
    client, _ = admin_client

    before = client.get("/api/audit").json()
    created = client.post(
        "/api/rooms",
        json={"name": "Audit Room", "room_type": "general", "capacity": 40},
    )
    assert created.status_code == 201
    created_id = created.json()["id"]

    room_logs = client.get("/api/audit", params={"entity_type": "room"}).json()
    assert any(
        item["action"] == "create"
        and item["entity_id"] == str(created_id)
        and "Audit Room" in item["summary"]
        for item in room_logs
    )

    rejected = client.post(
        "/api/rooms",
        json={"name": "Audit Room", "room_type": "general", "capacity": 40},
    )
    assert rejected.status_code == 409
    after_rejected = client.get("/api/audit", params={"entity_type": "room"}).json()
    assert len(after_rejected) == len(room_logs)

    schedules = client.get("/api/schedules").json()
    assert schedules
    schedule_id = schedules[0]["id"]
    detail = client.get(f"/api/schedules/{schedule_id}").json()
    assert detail["sessions"]
    session = detail["sessions"][0]
    moved = client.patch(
        f"/api/schedules/{schedule_id}/sessions/{session['id']}",
        json={
            "day": session["day"],
            "slot_id": session["time_slot_id"],
            "room_id": session["room_id"],
        },
    )
    assert moved.status_code == 200
    session_logs = client.get("/api/audit", params={"entity_type": "session"}).json()
    assert any(
        item["action"] == "move"
        and item["entity_id"] == str(session["id"])
        and f"schedule {schedule_id}" in item["summary"]
        for item in session_logs
    )

    unauth = TestClient(app)
    unauth.cookies.clear()
    assert unauth.get("/api/audit").status_code in (401, 403)
    assert len(client.get("/api/audit").json()) >= len(before) + 2


def test_spreadsheet_csv_merge_and_schedule_scope(admin_client):
    client, _ = admin_client

    rooms_before = client.get("/api/rooms").json()["rooms"]
    exported_rooms = client.get("/api/rooms/export?format=csv")
    assert exported_rooms.status_code == 200
    room_import = client.post(
        "/api/rooms/import",
        files={"file": ("rooms.csv", exported_rooms.content, "text/csv")},
    )
    assert room_import.status_code == 200
    assert room_import.json()["updated_count"] == len(rooms_before)
    assert room_import.json()["imported_count"] == 0
    assert len(client.get("/api/rooms").json()["rooms"]) == len(rooms_before)

    teachers_before = client.get("/api/teachers").json()
    teacher_export = client.get("/api/teachers/export?format=xlsx")
    assert teacher_export.status_code == 200
    teacher_import = client.post(
        "/api/teachers/import",
        files={"file": ("teachers.xlsx", teacher_export.content, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert teacher_import.status_code == 200
    assert teacher_import.json()["updated_count"] == len(teachers_before)

    sections_before = client.get("/api/sections").json()
    section_export = client.get("/api/sections/export?format=csv")
    assert section_export.status_code == 200
    section_import = client.post(
        "/api/sections/import",
        files={"file": ("sections.csv", section_export.content, "text/csv")},
    )
    assert section_import.status_code == 200
    assert section_import.json()["updated_count"] == len(sections_before)

    rows = [
        ["Name", "Room Type", "Capacity", "Active", "Notes"],
        ["Imported Lab", "computer", "40", "true", "CSV import"],
        ["Imported Lab", "computer", "45", "true", "duplicate natural key"],
        ["Invalid Room", "general", "0", "true", "bad capacity"],
    ]
    output = io.StringIO(newline="")
    csv.writer(output).writerows(rows)
    uploaded = output.getvalue().encode()
    preview = client.post(
        "/api/rooms/import/preview",
        files={"file": ("new-rooms.csv", uploaded, "text/csv")},
    )
    assert preview.status_code == 200
    assert preview.json()["valid_rows_count"] == 1
    assert preview.json()["error_count"] == 2
    imported = client.post(
        "/api/rooms/import",
        files={"file": ("new-rooms.csv", uploaded, "text/csv")},
    )
    assert imported.status_code == 200
    assert imported.json()["imported_count"] == 1
    assert imported.json()["error_count"] == 2

    schedule_id = client.get("/api/schedules").json()[0]["id"]
    schedule_export = client.get(f"/api/schedules/{schedule_id}/export?format=csv")
    assert schedule_export.status_code == 200
    session_import = client.post(
        f"/api/schedules/{schedule_id}/import",
        files={"file": ("schedule.csv", schedule_export.content, "text/csv")},
    )
    assert session_import.status_code == 200
    assert session_import.json()["imported_count"] == 0
    assert session_import.json()["updated_count"] == len(client.get(f"/api/schedules/{schedule_id}").json()["sessions"])

    wrong_schedule_rows = list(csv.reader(io.StringIO(schedule_export.text)))
    schedule_id_column = wrong_schedule_rows[0].index("Schedule ID")
    for row in wrong_schedule_rows[1:]:
        row[schedule_id_column] = "999999"
    wrong_output = io.StringIO(newline="")
    csv.writer(wrong_output).writerows(wrong_schedule_rows)
    rejected = client.post(
        f"/api/schedules/{schedule_id}/import",
        files={"file": ("wrong-schedule.csv", wrong_output.getvalue().encode(), "text/csv")},
    )
    assert rejected.status_code == 200
    assert rejected.json()["imported_count"] == 0
    assert rejected.json()["updated_count"] == 0
    assert rejected.json()["error_count"] == len(wrong_schedule_rows) - 1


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
