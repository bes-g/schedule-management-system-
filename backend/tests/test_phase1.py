"""Phase 1 tests: database seeding, Excel normalization, auth, and public/dashboard APIs."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.config import SEED_XLSX_PATH, settings
from app.database import Base, create_db_engine, get_db
from app.main import app
from app.models import Course, Room, ScheduledSession, Section, Teacher, TimeSlot
from app.services.excel_service import normalize_text, parse_curriculum_workbook
from app.services.seed_service import seed_database


@pytest.fixture()
def client(tmp_path: Path):
    db_file = tmp_path / "test_phase1.db"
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
    with TestClient(app) as test_client:
        yield test_client, TestingSessionLocal
    app.dependency_overrides.clear()
    test_engine.dispose()


def test_excel_normalization_and_seed_counts(client):
    _, SessionMaker = client
    cleaned, dirty = normalize_text("\xa0MEng5441  ")
    assert cleaned == "MEng5441"
    assert dirty is True

    parsed = parse_curriculum_workbook(SEED_XLSX_PATH)
    assert parsed.error_count == 0
    assert len(parsed.rows) == 79
    assert parsed.warning_count > 0  # NBSP, text ECTS, cross-semester duplicate MEng2072

    with SessionMaker() as db:
        rooms = db.scalars(select(Room)).all()
        assert len(rooms) == 11
        assert {r.name for r in rooms if r.room_type == "general"} == {
            "310",
            "311",
            "313",
            "319",
            "338",
            "339",
            "nb011",
        }
        assert {r.name for r in rooms if r.room_type == "drawing"} == {"320", "321"}
        assert {r.name for r in rooms if r.room_type == "workshop"} == {"Workshop"}
        assert {r.name for r in rooms if r.room_type == "computer"} == {"Lab-6"}

        courses = db.scalars(select(Course)).all()
        assert len(courses) == 79
        meng5441 = db.scalar(select(Course).where(Course.code == "MEng5441"))
        assert meng5441 is not None
        assert meng5441.ects == 5
        assert meng5441.title == "Supply Chain Management and Logistics"

        teachers = db.scalars(select(Teacher)).all()
        assert {t.name for t in teachers} == {"Mr. English", "Mr. Plilosopher", "Mr. Architect"}

        slots = db.scalars(select(TimeSlot)).all()
        assert len(slots) == 6
        assert sum(1 for s in slots if s.is_extended_exception) == 2

        sections = db.scalars(select(Section)).all()
        assert len(sections) == 18

        # Ensure idempotent re-seeding creates zero duplicates
        seed_database(db)
        assert len(db.scalars(select(Course)).all()) == 79
        assert len(db.scalars(select(Room)).all()) == 11


def test_auth_login_dashboard_and_password_change(client):
    test_client, _ = client

    # Public schedule & health work without auth
    health = test_client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    pub = test_client.get("/api/public/schedule")
    assert pub.status_code == 200
    assert pub.json()["found"] is False

    # Dashboard requires admin auth
    unauth_dash = test_client.get("/api/dashboard")
    assert unauth_dash.status_code == 401

    # Wrong password rejected
    bad_login = test_client.post("/api/auth/login", json={"password": "wrong"})
    assert bad_login.status_code == 401

    # Valid login succeeds and sets session cookie
    ok_login = test_client.post("/api/auth/login", json={"password": settings.DEFAULT_ADMIN_PASSWORD})
    assert ok_login.status_code == 200
    assert ok_login.json()["authenticated"] is True

    dash = test_client.get("/api/dashboard")
    assert dash.status_code == 200
    data = dash.json()
    assert data["total_rooms"] == 11
    assert data["total_courses"] == 79
    assert data["total_teachers"] == 3
    assert data["active_sections"] == 18

    # Change password
    bad_pw_change = test_client.post(
        "/api/auth/change-password",
        json={"old_password": "nope", "new_password": "newpass123"},
    )
    assert bad_pw_change.status_code == 400

    ok_pw_change = test_client.post(
        "/api/auth/change-password",
        json={"old_password": settings.DEFAULT_ADMIN_PASSWORD, "new_password": "newpass123"},
    )
    assert ok_pw_change.status_code == 200

    # Logout, verify old password fails, new password succeeds
    test_client.post("/api/auth/logout")
    assert test_client.get("/api/dashboard").status_code == 401
    assert test_client.post("/api/auth/login", json={"password": settings.DEFAULT_ADMIN_PASSWORD}).status_code == 401
    assert test_client.post("/api/auth/login", json={"password": "newpass123"}).status_code == 200


def test_teacher_requests_decisions_and_private_notifications(client):
    test_client, SessionMaker = client
    assert test_client.post("/api/auth/login", json={"password": settings.DEFAULT_ADMIN_PASSWORD}).status_code == 200

    teacher_a = test_client.post(
        "/api/teachers",
        json={"name": "Teacher A", "email": "teacher-a@example.edu", "password": "secret-a"},
    )
    teacher_b = test_client.post(
        "/api/teachers",
        json={"name": "Teacher B", "email": "teacher-b@example.edu", "password": "secret-b"},
    )
    assert teacher_a.status_code == teacher_b.status_code == 201

    with SessionMaker() as db:
        original_sessions = [
            (s.id, s.day, s.slot_code, s.teacher_id)
            for s in db.scalars(select(ScheduledSession).order_by(ScheduledSession.id)).all()
        ]

    assert test_client.post("/api/auth/logout").status_code == 200
    assert test_client.post(
        "/api/auth/teacher-login",
        json={"email": "TEACHER-A@EXAMPLE.EDU", "password": "secret-a"},
    ).json()["role"] == "teacher"
    request_a = test_client.post(
        "/api/me/change-requests", json={"request_text": "Please adjust my class time"}
    )
    assert request_a.status_code == 201
    request_a_id = request_a.json()["id"]
    assert request_a.json()["status"] == "pending"
    assert test_client.get("/api/me/change-requests").json()[0]["id"] == request_a_id

    assert test_client.post("/api/auth/logout").status_code == 200
    assert test_client.post(
        f"/api/change-requests/{request_a_id}/decision",
        json={"status": "approved"},
    ).status_code == 401
    assert test_client.post(
        "/api/auth/teacher-login",
        json={"email": "teacher-b@example.edu", "password": "secret-b"},
    ).status_code == 200
    request_b = test_client.post(
        "/api/me/change-requests", json={"request_text": "A different request"}
    )
    assert request_b.status_code == 201
    assert [r["id"] for r in test_client.get("/api/me/change-requests").json()] == [request_b.json()["id"]]
    assert test_client.get("/api/me/notifications").json() == []
    assert test_client.post(
        f"/api/me/notifications/{request_a_id}/read"
    ).status_code == 404

    assert test_client.post("/api/auth/logout").status_code == 200
    assert test_client.post("/api/auth/login", json={"password": settings.DEFAULT_ADMIN_PASSWORD}).status_code == 200
    decision = test_client.post(
        f"/api/change-requests/{request_a_id}/decision",
        json={"status": "approved", "note": "The change is approved."},
    )
    assert decision.status_code == 200
    assert decision.json()["status"] == "approved"
    assert decision.json()["note"] == "The change is approved."

    assert test_client.post("/api/auth/logout").status_code == 200
    assert test_client.post(
        "/api/auth/teacher-login",
        json={"email": "teacher-a@example.edu", "password": "secret-a"},
    ).status_code == 200
    notices = test_client.get("/api/me/notifications").json()
    assert len(notices) == 1
    assert notices[0]["type"] == "change_request_decision"
    assert notices[0]["change_request_id"] == request_a_id
    assert notices[0]["status"] == "approved"
    assert notices[0]["note"] == "The change is approved."
    assert notices[0]["is_read"] is False
    assert test_client.post(f"/api/me/notifications/{notices[0]['id']}/read").json()["is_read"] is True
    assert test_client.post("/api/auth/logout").status_code == 200
    test_client.post(
        "/api/auth/teacher-login",
        json={"email": "teacher-a@example.edu", "password": "secret-a"},
    )
    assert test_client.get("/api/me/notifications").json()[0]["is_read"] is True
    assert test_client.get("/api/me/change-requests").json()[0]["note"] == "The change is approved."

    with SessionMaker() as db:
        current_sessions = [
            (s.id, s.day, s.slot_code, s.teacher_id)
            for s in db.scalars(select(ScheduledSession).order_by(ScheduledSession.id)).all()
        ]
    assert current_sessions == original_sessions
