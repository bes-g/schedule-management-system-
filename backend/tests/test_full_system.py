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
from app.models import Course, Room, Schedule, Section, Teacher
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


def test_named_semesters_activate_without_removing_catalog(admin_client):
    client, _session_maker = admin_client

    dashboard = client.get("/api/dashboard")
    assert dashboard.status_code == 200
    assert dashboard.json()["active_semester_name"]

    courses_before = client.get("/api/courses")
    schedules_before = client.get("/api/schedules")
    assert courses_before.status_code == 200
    assert schedules_before.status_code == 200
    course_count = len(courses_before.json())
    schedule_count = len(schedules_before.json())

    created = client.post(
        "/api/semesters",
        json={"name": "2018 E.C. Semester 2", "academic_year": 2026, "term": 2},
    )
    assert created.status_code == 201
    created_body = created.json()
    assert created_body["start_date"] is None
    assert created_body["end_date"] is None
    assert created_body["is_active"] is False

    activated = client.post(f"/api/semesters/{created_body['id']}/activate")
    assert activated.status_code == 200
    assert activated.json()["is_active"] is True

    listing = client.get("/api/semesters")
    assert listing.status_code == 200
    active_rows = [row for row in listing.json() if row["is_active"]]
    assert len(active_rows) == 1
    assert active_rows[0]["id"] == created_body["id"]

    dash_after = client.get("/api/dashboard").json()
    assert dash_after["academic_year"] == 2026
    assert dash_after["semester"] == 2
    assert dash_after["active_semester_name"] == "2018 E.C. Semester 2"
    assert len(client.get("/api/courses").json()) == course_count
    assert len(client.get("/api/schedules").json()) == schedule_count

    second = client.post(
        "/api/semesters",
        json={
            "name": "2019 E.C. Semester 1",
            "academic_year": 2027,
            "term": 1,
            "start_date": None,
            "end_date": None,
        },
    )
    assert second.status_code == 201
    switched = client.post(f"/api/semesters/{second.json()['id']}/activate")
    assert switched.status_code == 200

    by_id = {row["id"]: row for row in client.get("/api/semesters").json()}
    assert by_id[second.json()["id"]]["is_active"] is True
    assert by_id[created_body["id"]]["is_active"] is False
    dash_switched = client.get("/api/dashboard").json()
    assert dash_switched["academic_year"] == 2027
    assert dash_switched["semester"] == 1

    rejected = client.post(
        "/api/semesters",
        json={
            "name": "Bad dates",
            "academic_year": 2025,
            "term": 1,
            "start_date": "2026-06-01",
            "end_date": "2026-01-01",
        },
    )
    assert rejected.status_code == 400
    assert client.get("/api/dashboard").status_code == 200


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
