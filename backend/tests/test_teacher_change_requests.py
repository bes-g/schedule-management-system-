from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.database import Base, create_db_engine, get_db
from app.main import app
from app.models import Room, Schedule, ScheduledSession, Teacher, TimeSlot
from app.services.seed_service import seed_database


@pytest.fixture()
def client(tmp_path: Path):
    test_engine = create_db_engine(f"sqlite:///{(tmp_path / 'teacher_requests.db').as_posix()}")
    Base.metadata.create_all(bind=test_engine)
    session_maker = sessionmaker(bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    with session_maker() as db:
        seed_database(db)

    def override_get_db():
        db = session_maker()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        test_client.post("/api/auth/login", json={"password": settings.DEFAULT_ADMIN_PASSWORD})
        with session_maker() as db:
            teachers = db.scalars(select(Teacher).order_by(Teacher.id)).all()[:2]
            room = db.scalar(select(Room).order_by(Room.id))
            slot = db.scalar(select(TimeSlot).order_by(TimeSlot.id))
            schedule = Schedule(name="Published teacher test", academic_year=2025, semester=2, status="published")
            db.add(schedule)
            db.flush()
            sessions = []
            for teacher in teachers:
                session = ScheduledSession(
                    schedule_id=schedule.id,
                    teacher_id=teacher.id,
                    room_id=room.id,
                    time_slot_id=slot.id,
                    day="mon",
                    course_code="TEST",
                    course_title="Test Course",
                    course_color="#123456",
                    room_name=room.name,
                    room_type=room.room_type,
                    teacher_name=teacher.name,
                    slot_code=slot.code,
                    slot_label=slot.label,
                    start_time=slot.start_time,
                    end_time=slot.end_time,
                    year=1,
                    section_label="1",
                    student_count=10,
                )
                db.add(session)
                sessions.append(session)
            db.commit()
            teacher_info = [(teacher.id, teacher.name) for teacher in teachers]
            session_ids = [session.id for session in sessions]

        for teacher_id, _ in teacher_info:
            assert test_client.put(
                f"/api/teachers/{teacher_id}/password",
                json={"password": "teacher-pass"},
            ).status_code == 200
        yield test_client, teacher_info, session_ids
    app.dependency_overrides.clear()
    test_engine.dispose()


def test_teacher_requests_validate_targets_preserve_schedule_and_are_private(client):
    test_client, teachers, session_ids = client
    teacher_a_id, teacher_a_name = teachers[0]
    teacher_b_id, teacher_b_name = teachers[1]

    login_a = test_client.post(
        "/api/auth/teacher-login",
        json={"teacher_name": teacher_a_name, "password": "teacher-pass"},
    )
    assert login_a.status_code == 200
    assert login_a.json()["role"] == "teacher"
    assert "cs_v2_session" in test_client.cookies

    week_before = test_client.get("/api/me/week").json()
    assert [session["id"] for session in week_before["sessions"]] == [session_ids[0]]
    assert week_before["sessions"][0]["day"] == "mon"

    assert test_client.post(
        "/api/me/change-requests",
        json={
            "session_id": session_ids[0],
            "request_type": "reschedule",
            "reason": "Need another time",
            "target_day": "tue",
            "target_room_id": week_before["rooms"][0]["id"],
        },
    ).status_code == 422
    assert test_client.post(
        "/api/me/change-requests",
        json={"session_id": session_ids[0], "request_type": "cancel", "reason": "   "},
    ).status_code == 422

    for request_type in ("reschedule", "swap_room", "makeup"):
        created = test_client.post(
            "/api/me/change-requests",
            json={
                "session_id": session_ids[0],
                "request_type": request_type,
                "reason": "Need an adjustment",
                "target_day": "tue",
                "target_time_slot_id": week_before["time_slots"][0]["id"],
                "target_room_id": week_before["rooms"][0]["id"],
            },
        )
        assert created.status_code == 201
        assert created.json()["status"] == "pending"
    cancel = test_client.post(
        "/api/me/change-requests",
        json={"session_id": session_ids[0], "request_type": "cancel", "reason": "No longer available"},
    )
    assert cancel.status_code == 201
    assert cancel.json()["target_room_id"] is None
    assert len(test_client.get("/api/me/change-requests").json()) == 4
    week_after = test_client.get("/api/me/week").json()
    assert week_after["sessions"][0]["day"] == week_before["sessions"][0]["day"]

    login_b = test_client.post(
        "/api/auth/teacher-login",
        json={"teacher_name": teacher_b_name, "password": "teacher-pass"},
    )
    assert login_b.status_code == 200
    assert [session["id"] for session in test_client.get("/api/me/week").json()["sessions"]] == [
        session_ids[1]
    ]
    own_request = test_client.post(
        "/api/me/change-requests",
        json={"session_id": session_ids[1], "request_type": "cancel", "reason": "Teacher B request"},
    )
    assert own_request.status_code == 201
    assert [request["id"] for request in test_client.get("/api/me/change-requests").json()] == [
        own_request.json()["id"]
    ]
    assert teacher_a_id != teacher_b_id
