"""Comprehensive tests for Phases 2-4: CP-SAT invariants, slots, sections, Excel, and PDF."""

from __future__ import annotations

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
from app.models import AdminAccount, Course, Room, Schedule, ScheduledSession, Section, Teacher, TimeSlot, User
from app.security import verify_password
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


def test_move_returns_each_clash_as_its_own_message(admin_client):
    client, SessionMaker = admin_client
    listed = client.get("/api/schedules")
    assert listed.status_code == 200
    legacy = next(item for item in listed.json() if "2019" in item["name"])
    opened = client.get(f"/api/schedules/{legacy['id']}")
    assert opened.status_code == 200
    schedule_id = legacy["id"]

    with SessionMaker() as db:
        slots = {slot.code: slot for slot in db.scalars(select(TimeSlot)).all()}
        teacher = Teacher(
            name="Prof. Clash Only",
            max_hours_per_day=6,
            availability_json=json.dumps(
                {
                    "mon": ["M1", "M2", "A1", "A2"],
                    "tue": ["M1", "M2", "A1", "A2"],
                    "wed": ["M1", "M2", "A1", "A2"],
                    "thu": ["M1", "M2", "A1", "A2"],
                }
            ),
        )
        rooms = [
            Room(name="Clash-A", room_type="general", capacity=40),
            Room(name="Clash-B", room_type="general", capacity=40),
            Room(name="Clash-C", room_type="general", capacity=40),
            Room(name="Clash-D", room_type="general", capacity=40),
            Room(name="Clash-E", room_type="general", capacity=40),
            Room(name="Clash-F", room_type="general", capacity=40),
            Room(name="Clash-G", room_type="general", capacity=40),
            Room(name="Clash-H", room_type="general", capacity=40),
            Room(name="Clash-Tiny", room_type="general", capacity=5),
            Room(name="Clash-Shop", room_type="workshop", capacity=40),
        ]
        db.add(teacher)
        db.add_all(rooms)
        db.flush()
        room_by_name = {room.name: room for room in rooms}

        def add_session(code, day, slot_code, room_name, year, section, teacher_name="TBA", teacher_id=None, room_type="general", students=10):
            slot = slots[slot_code]
            room = room_by_name[room_name]
            sess = ScheduledSession(
                schedule_id=schedule_id,
                teacher_id=teacher_id,
                room_id=room.id,
                time_slot_id=slot.id,
                day=day,
                course_code=code,
                course_title=code,
                room_name=room.name,
                room_type=room_type,
                teacher_name=teacher_name,
                slot_code=slot.code,
                slot_label=slot.label,
                start_time=slot.start_time,
                end_time=slot.end_time,
                year=year,
                section_label=section,
                student_count=students,
            )
            db.add(sess)
            db.flush()
            return sess.id

        room_mover = add_session("ROOM-MOVER", "tue", "M1", "Clash-B", 9, "other")
        add_session("ROOM-HOLDER", "mon", "M1", "Clash-A", 9, "room-sec")
        section_mover = add_session("SECTION-MOVER", "thu", "M1", "Clash-D", 9, "shared")
        add_session("SECTION-HOLDER", "wed", "M1", "Clash-C", 9, "shared")
        both_mover = add_session("BOTH-MOVER", "tue", "A2", "Clash-F", 9, "both")
        add_session("BOTH-HOLDER", "mon", "A2", "Clash-E", 9, "both")
        teacher_mover = add_session(
            "TEACHER-MOVER",
            "tue",
            "A1",
            "Clash-H",
            7,
            "t2",
            teacher_name="Prof. Clash Only",
            teacher_id=teacher.id,
        )
        add_session(
            "TEACHER-HOLDER",
            "mon",
            "A1",
            "Clash-G",
            8,
            "t1",
            teacher_name="Prof. Clash Only",
            teacher_id=teacher.id,
        )
        capacity_mover = add_session("CAPACITY-MOVER", "tue", "M2", "Clash-B", 6, "cap", students=80)
        workshop_mover = add_session("SHOP-MOVER", "tue", "A1", "Clash-Shop", 5, "shop", room_type="workshop")
        general_mover = add_session("GENERAL-MOVER", "wed", "A2", "Clash-D", 5, "gen")
        db.commit()
        slot_ids = {code: slot.id for code, slot in slots.items()}
        room_ids = {room.name: room.id for room in rooms}

    def move(session_id, day, slot_code, room_name):
        return client.patch(
            f"/api/schedules/{schedule_id}/sessions/{session_id}",
            json={
                "day": day,
                "slot_id": slot_ids[slot_code],
                "room_id": room_ids[room_name],
                "is_locked": False,
            },
        )

    def conflicts_of(response):
        detail = response.json()["detail"]
        assert isinstance(detail, dict)
        items = detail["conflicts"]
        assert items
        assert detail != " ".join(item["message"] for item in items)
        return items

    def placement(session_id):
        with SessionMaker() as db:
            row = db.get(ScheduledSession, session_id)
            return (row.day, row.slot_code, row.room_name)

    room_clash = move(room_mover, "mon", "M1", "Clash-A")
    assert room_clash.status_code == 409
    assert [item["code"] for item in conflicts_of(room_clash)] == ["room_busy"]
    assert placement(room_mover) == ("tue", "M1", "Clash-B")

    section_clash = move(section_mover, "wed", "M1", "Clash-D")
    assert section_clash.status_code == 409
    assert [item["code"] for item in conflicts_of(section_clash)] == ["section_clash"]
    assert placement(section_mover) == ("thu", "M1", "Clash-D")

    both = move(both_mover, "mon", "A2", "Clash-E")
    assert both.status_code == 409
    both_items = conflicts_of(both)
    assert [item["code"] for item in both_items] == ["room_busy", "section_clash"]
    assert all(item["message"] for item in both_items)
    assert placement(both_mover) == ("tue", "A2", "Clash-F")

    instructor = move(teacher_mover, "mon", "A1", "Clash-H")
    assert instructor.status_code == 409
    assert [item["code"] for item in conflicts_of(instructor)] == ["instructor_busy"]
    assert placement(teacher_mover) == ("tue", "A1", "Clash-H")

    unavailable = move(teacher_mover, "fri", "A2", "Clash-H")
    assert unavailable.status_code == 409
    assert [item["code"] for item in conflicts_of(unavailable)] == ["outside_availability"]
    assert placement(teacher_mover) == ("tue", "A1", "Clash-H")

    crowded = move(capacity_mover, "tue", "M2", "Clash-Tiny")
    assert crowded.status_code == 400
    assert [item["code"] for item in conflicts_of(crowded)] == ["over_capacity"]
    assert placement(capacity_mover) == ("tue", "M2", "Clash-B")

    workshop = move(workshop_mover, "tue", "A1", "Clash-B")
    assert workshop.status_code == 400
    workshop_items = conflicts_of(workshop)
    assert [item["code"] for item in workshop_items] == ["room_type_mismatch"]
    assert "cannot use" in workshop_items[0]["message"]
    assert "workshop" in workshop_items[0]["message"]
    assert "general" in workshop_items[0]["message"]
    assert placement(workshop_mover) == ("tue", "A1", "Clash-Shop")

    general = move(general_mover, "wed", "A2", "Clash-Shop")
    assert general.status_code == 400
    general_message = conflicts_of(general)[0]["message"]
    assert conflicts_of(general)[0]["code"] == "room_type_mismatch"
    assert "general" in general_message and "workshop" in general_message
    assert "cannot use" not in general_message

    saved = move(room_mover, "fri", "A2", "Clash-B")
    assert saved.status_code == 200
    assert saved.json()["day"] == "fri"
    assert saved.json()["slot_code"] == "A2"
    assert "conflicts" not in saved.json()
    assert placement(room_mover) == ("fri", "A2", "Clash-B")

    assert client.get("/api/schedules").status_code == 200
    reopened = client.get(f"/api/schedules/{schedule_id}")
    assert reopened.status_code == 200
    assert any(item["id"] == room_mover for item in reopened.json()["sessions"])


def test_empty_draft_and_unpublish_leave_other_schedules_alone(admin_client):
    client, _SessionMaker = admin_client
    listed = client.get("/api/schedules")
    assert listed.status_code == 200
    seeded = next(item for item in listed.json() if "2019" in item["name"])
    before = client.get(f"/api/schedules/{seeded['id']}")
    assert before.status_code == 200
    before_ids = [item["id"] for item in before.json()["sessions"]]
    assert before_ids

    created = client.post(
        "/api/schedules",
        json={"name": "Empty draft check", "academic_year": 2026, "semester": 1},
    )
    assert created.status_code == 201
    draft = created.json()
    assert draft["status"] == "draft"
    assert draft["session_count"] == 0
    assert draft["solver_status"] == "EMPTY"

    names = {item["name"] for item in client.get("/api/schedules").json()}
    assert "Empty draft check" in names
    detail = client.get(f"/api/schedules/{draft['id']}")
    assert detail.status_code == 200
    assert detail.json()["sessions"] == []

    untouched = client.get(f"/api/schedules/{seeded['id']}")
    assert [item["id"] for item in untouched.json()["sessions"]] == before_ids

    published = client.post(f"/api/schedules/{seeded['id']}/publish")
    assert published.status_code == 200
    portal = client.get("/api/public/schedule")
    assert portal.status_code == 200
    assert portal.json()["found"] is True
    assert portal.json()["schedule_id"] == seeded["id"]

    published_draft = client.post(f"/api/schedules/{draft['id']}/publish")
    assert published_draft.status_code == 200
    statuses = {item["id"]: item["status"] for item in client.get("/api/schedules").json()}
    assert statuses[draft["id"]] == "published"
    assert statuses[seeded["id"]] == "draft"
    assert sum(status == "published" for status in statuses.values()) == 1
    portal = client.get("/api/public/schedule").json()
    assert portal["found"] is True
    assert portal["schedule_id"] == draft["id"]
    assert portal["sessions"] == []

    unpublished = client.post(f"/api/schedules/{draft['id']}/unpublish")
    assert unpublished.status_code == 200
    portal = client.get("/api/public/schedule").json()
    assert portal["found"] is False
    assert portal.get("schedule_id") is None

    not_published = client.post(f"/api/schedules/{draft['id']}/unpublish")
    assert not_published.status_code == 400

    deleted = client.delete(f"/api/schedules/{draft['id']}")
    assert deleted.status_code == 200
    remaining = client.get(f"/api/schedules/{seeded['id']}")
    assert remaining.status_code == 200
    assert [item["id"] for item in remaining.json()["sessions"]] == before_ids
    assert all(item["id"] != draft["id"] for item in client.get("/api/schedules").json())


def test_users_invite_bulk_and_password_reset(admin_client):
    client, SessionMaker = admin_client
    dashboard = client.get("/api/dashboard")
    assert dashboard.status_code == 200

    listed = client.get("/api/users")
    assert listed.status_code == 200
    people = listed.json()
    assert all("password_hash" not in person and "temporary_password" not in person for person in people)
    admin = next(person for person in people if person["role"] == "admin")
    assert admin["name"] == "Admin"
    assert admin["email"] == "admin@local"

    invited = client.post(
        "/api/users",
        json={"name": "Invited Teacher", "email": "teacher@school.edu", "role": "teacher"},
    )
    assert invited.status_code == 201
    teacher = invited.json()
    assert teacher["role"] == "teacher"
    assert teacher["temporary_password"]
    assert "password_hash" not in teacher
    rejected = client.post(
        "/api/users",
        json={"name": "Second Admin", "email": "other@school.edu", "role": "admin"},
    )
    assert rejected.status_code == 400

    with SessionMaker() as db:
        for index, section_name in enumerate(("Bulk A", "Bulk B", "Bulk C"), start=1):
            db.add(Section(year=9, name=section_name, student_count=20, sort_order=index))
        db.commit()

    csv_text = "\n".join(
        [
            "name,email,section",
            "Ada One,ada.one@school.edu,Bulk A",
            "Ada Two,ada.two@school.edu,Bulk B",
            "Ada Three,ada.three@school.edu,Bulk C",
            "Bad Person,not-an-email,Bulk A",
        ]
    )
    bulk = client.post("/api/users/bulk", json={"csv": csv_text})
    assert bulk.status_code == 200
    created = bulk.json()["created"]
    errors = bulk.json()["errors"]
    assert len(created) == 3
    assert {item["email"] for item in created} == {
        "ada.one@school.edu",
        "ada.two@school.edu",
        "ada.three@school.edu",
    }
    assert all(item["role"] == "student" and item["temporary_password"] for item in created)
    assert errors == [{"row": 5, "message": "Email is not valid."}]

    again = client.get("/api/users")
    assert again.status_code == 200
    emails = {item["email"] for item in again.json()}
    assert "teacher@school.edu" in emails
    assert "ada.one@school.edu" in emails
    assert all("temporary_password" not in item and "password_hash" not in item for item in again.json())

    student = created[0]
    old_password = student["temporary_password"]
    reset = client.post(f"/api/users/{student['id']}/reset-password")
    assert reset.status_code == 200
    new_password = reset.json()["password"]
    assert new_password != old_password
    with SessionMaker() as db:
        stored = db.get(User, student["id"])
        assert stored is not None
        assert stored.password_hash != new_password
        assert stored.password_hash.startswith("scrypt$")
        assert verify_password(new_password, stored.password_hash)
        assert not verify_password(old_password, stored.password_hash)

    admin_reset = client.post(f"/api/users/{admin['id']}/reset-password")
    assert admin_reset.status_code == 200
    admin_password = admin_reset.json()["password"]
    with SessionMaker() as db:
        admin_user = db.get(User, admin["id"])
        account = db.scalar(select(AdminAccount).where(AdminAccount.username == "admin"))
        assert admin_user is not None and account is not None
        assert admin_user.password_hash == account.password_hash
        assert admin_user.password_hash != admin_password
        assert verify_password(admin_password, account.password_hash)
        assert not verify_password(settings.DEFAULT_ADMIN_PASSWORD, account.password_hash)

    old_login = client.post("/api/auth/login", json={"password": settings.DEFAULT_ADMIN_PASSWORD})
    assert old_login.status_code == 401
    new_login = client.post("/api/auth/login", json={"password": admin_password})
    assert new_login.status_code == 200
    assert client.get("/api/dashboard").status_code == 200

    changed = "changed-admin-pass"
    updated = client.post(
        "/api/auth/change-password",
        json={"old_password": admin_password, "new_password": changed},
    )
    assert updated.status_code == 200
    with SessionMaker() as db:
        admin_user = db.get(User, admin["id"])
        account = db.scalar(select(AdminAccount).where(AdminAccount.username == "admin"))
        assert admin_user is not None and account is not None
        assert admin_user.password_hash == account.password_hash
        assert verify_password(changed, account.password_hash)
        assert not verify_password(admin_password, account.password_hash)
    assert client.post("/api/auth/login", json={"password": admin_password}).status_code == 401
    assert client.post("/api/auth/login", json={"password": changed}).status_code == 200
