from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from app.database import Base, create_db_engine, get_db
from app.main import app
from app.models import AppSetting, Room, Schedule, ScheduledSession
from app.services.seed_service import seed_database


@pytest.fixture()
def client(tmp_path: Path):
    test_engine = create_db_engine(f"sqlite:///{(tmp_path / 'free_rooms.db').as_posix()}")
    Base.metadata.create_all(bind=test_engine)
    session_factory = sessionmaker(
        bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False
    )
    with session_factory() as db:
        seed_database(db)

    def override_get_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client, session_factory
    app.dependency_overrides.clear()
    test_engine.dispose()


def _add_session(db, room: Room, status: str, day: str, start: str, end: str) -> None:
    schedule = Schedule(name=f"{status} schedule", academic_year=2025, semester=2, status=status)
    db.add(schedule)
    db.flush()
    db.add(
        ScheduledSession(
            schedule_id=schedule.id,
            room_id=room.id,
            day=day,
            course_code="TEST",
            course_title="Test session",
            course_color="#000000",
            room_name=room.name,
            room_type=room.room_type,
            teacher_name="Test teacher",
            slot_code="TEST",
            slot_label="Test session",
            start_time=start,
            end_time=end,
            year=1,
            section_label="1",
            student_count=10,
        )
    )
    db.commit()


def test_free_rooms_filters_published_overlaps_and_inactive_rooms(client):
    test_client, session_factory = client
    with session_factory() as db:
        occupied = db.scalar(select(Room).where(Room.name == "310"))
        draft_only = db.scalar(select(Room).where(Room.name == "311"))
        inactive = Room(name="Inactive test room", room_type="general", capacity=20, is_active=False)
        free = Room(name="Free test room", room_type="drawing", capacity=42, is_active=True)
        assert occupied and draft_only
        db.add_all([inactive, free])
        db.commit()
        _add_session(db, occupied, "published", "mon", "08:00", "10:20")
        _add_session(db, draft_only, "draft", "mon", "08:00", "10:20")
        free_id = free.id

    response = test_client.get("/api/rooms/free?day=mon&time=08:00")
    assert response.status_code == 200
    result = response.json()
    returned = {room["id"]: room for room in result["rooms"]}
    assert occupied.id not in returned
    assert draft_only.id in returned
    assert inactive.id not in returned
    assert returned[free_id]["capacity"] == 42
    assert returned[free_id]["room_type"] == "drawing"
    assert result["is_working_day"] is True
    assert result["message"] is None

    at_end = test_client.get("/api/rooms/free?day=mon&time=10:20").json()
    assert occupied.id in {room["id"] for room in at_end["rooms"]}


def test_non_working_day_still_returns_rooms_and_invalid_moments_are_rejected(client):
    test_client, _ = client
    response = test_client.get("/api/rooms/free?day=sun&time=08:00")
    assert response.status_code == 200
    result = response.json()
    assert result["is_working_day"] is False
    assert "not a working day" in result["message"]
    assert result["rooms"]

    assert test_client.get("/api/rooms/free?day=holiday&time=08:00").status_code == 400
    assert test_client.get("/api/rooms/free?day=&time=08:00").status_code == 400
    assert test_client.get("/api/rooms/free?day=mon&time=24:00").status_code == 400
    assert test_client.get("/api/rooms/free?day=mon&time=8:00").status_code == 422


def test_default_moment_and_free_room_lookup_do_not_write(client):
    test_client, session_factory = client
    with session_factory() as db:
        before = {
            model.__tablename__: db.scalar(select(func.count()).select_from(model))
            for model in (AppSetting, Room, Schedule, ScheduledSession)
        }

    response = test_client.get("/api/rooms/free")
    assert response.status_code == 200
    result = response.json()
    assert result["day"] in {"mon", "tue", "wed", "thu", "fri", "sat", "sun"}
    assert len(result["time"]) == 5

    with session_factory() as db:
        after = {
            model.__tablename__: db.scalar(select(func.count()).select_from(model))
            for model in (AppSetting, Room, Schedule, ScheduledSession)
        }
    assert after == before
