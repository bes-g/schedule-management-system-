"""SQLAlchemy ORM models for rooms, curriculum, teachers, sections, settings, and schedules."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class RoomType(Base):
    """Catalog of standard and admin-defined room types."""

    __tablename__ = "room_types"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    display_name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    color: Mapped[str] = mapped_column(String(16), default="#6366f1", nullable=False)
    is_preset: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Room(Base):
    """Physical classroom, drawing studio, workshop, or computer lab."""

    __tablename__ = "rooms"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    room_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    capacity: Mapped[int] = mapped_column(Integer, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_preset: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notes: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Course(Base):
    """Curriculum course imported from Excel or edited by the admin."""

    __tablename__ = "courses"
    __table_args__ = (
        UniqueConstraint("year", "semester", "code", "elective_stream", name="uq_course_term_code_stream"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    year: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    semester: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    ects: Mapped[int] = mapped_column(Integer, nullable=False)
    required_room_type: Mapped[str] = mapped_column(String(64), default="general", nullable=False)
    elective_stream: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    allow_extended_block: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    color: Mapped[str] = mapped_column(String(16), default="#4f46e5", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notes: Mapped[str | None] = mapped_column(String(255), nullable=True)

    assignments: Mapped[list[CourseAssignment]] = relationship(
        back_populates="course", cascade="all, delete-orphan"
    )


class Teacher(Base):
    """Instructor with availability windows and daily teaching hour limits."""

    __tablename__ = "teachers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    email: Mapped[str | None] = mapped_column(String(128), nullable=True)
    max_hours_per_day: Mapped[float] = mapped_column(Float, default=6.0, nullable=False)
    availability_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    is_preset: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notes: Mapped[str | None] = mapped_column(String(255), nullable=True)

    assignments: Mapped[list[CourseAssignment]] = relationship(back_populates="teacher")


class TeacherAccount(Base):
    """Teacher login credentials, kept separate from scheduling profile data."""

    __tablename__ = "teacher_accounts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    teacher_id: Mapped[int] = mapped_column(
        ForeignKey("teachers.id", ondelete="CASCADE"), unique=True, nullable=False, index=True
    )
    password_hash: Mapped[str] = mapped_column(String(256), nullable=False)


class Section(Base):
    """Student cohort / section or upper-year stream per academic year."""

    __tablename__ = "sections"
    __table_args__ = (UniqueConstraint("year", "name", name="uq_section_year_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    year: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    stream: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    student_count: Mapped[int] = mapped_column(Integer, default=35, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    assignments: Mapped[list[CourseAssignment]] = relationship(
        back_populates="section", cascade="all, delete-orphan"
    )


class CourseAssignment(Base):
    """Assigns a teacher and optional merge group to a (course, section) pair."""

    __tablename__ = "course_assignments"
    __table_args__ = (UniqueConstraint("course_id", "section_id", name="uq_course_section_assignment"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), nullable=False)
    section_id: Mapped[int] = mapped_column(ForeignKey("sections.id", ondelete="CASCADE"), nullable=False)
    teacher_id: Mapped[int | None] = mapped_column(ForeignKey("teachers.id", ondelete="SET NULL"), nullable=True)
    combine_group: Mapped[str | None] = mapped_column(String(64), nullable=True)

    course: Mapped[Course] = relationship(back_populates="assignments")
    section: Mapped[Section] = relationship(back_populates="assignments")
    teacher: Mapped[Teacher | None] = relationship(back_populates="assignments")


class TimeSlot(Base):
    """Configurable class period block with duration and 4-hour exception rule."""

    __tablename__ = "time_slots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    label: Mapped[str] = mapped_column(String(64), nullable=False)
    half_day: Mapped[str] = mapped_column(String(16), nullable=False)  # "morning" | "afternoon"
    start_time: Mapped[str] = mapped_column(String(8), nullable=False)  # "08:00"
    end_time: Mapped[str] = mapped_column(String(8), nullable=False)  # "10:20"
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    is_extended_exception: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class AppSetting(Base):
    """Key-value JSON settings store (days, lunch, ECTS mapping, academic term)."""

    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value_json: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class AdminAccount(Base):
    """Single admin account storing salted scrypt password hash."""

    __tablename__ = "admin_accounts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(256), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Schedule(Base):
    """Saved generated timetable for an academic year and semester."""

    __tablename__ = "schedules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    academic_year: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    semester: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(24), default="draft", nullable=False)  # "draft" | "published"
    is_stale: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    stale_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    solver_status: Mapped[str] = mapped_column(String(32), default="OPTIMAL", nullable=False)
    solver_time_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    diagnostics_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    config_snapshot_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    sessions: Mapped[list[ScheduledSession]] = relationship(
        back_populates="schedule", cascade="all, delete-orphan"
    )


class ScheduledSession(Base):
    """Individual scheduled class block placed in a room, day, and time slot."""

    __tablename__ = "scheduled_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    schedule_id: Mapped[int] = mapped_column(ForeignKey("schedules.id", ondelete="CASCADE"), nullable=False, index=True)
    course_id: Mapped[int | None] = mapped_column(ForeignKey("courses.id", ondelete="SET NULL"), nullable=True)
    teacher_id: Mapped[int | None] = mapped_column(ForeignKey("teachers.id", ondelete="SET NULL"), nullable=True)
    room_id: Mapped[int | None] = mapped_column(ForeignKey("rooms.id", ondelete="SET NULL"), nullable=True)
    time_slot_id: Mapped[int | None] = mapped_column(ForeignKey("time_slots.id", ondelete="SET NULL"), nullable=True)
    day: Mapped[str] = mapped_column(String(16), nullable=False)
    is_locked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Snapshot fields so historical saved schedules stay legible even if master data later changes
    course_code: Mapped[str] = mapped_column(String(64), nullable=False)
    course_title: Mapped[str] = mapped_column(String(255), nullable=False)
    course_color: Mapped[str] = mapped_column(String(16), default="#4f46e5", nullable=False)
    room_name: Mapped[str] = mapped_column(String(64), nullable=False)
    room_type: Mapped[str] = mapped_column(String(64), nullable=False)
    teacher_name: Mapped[str] = mapped_column(String(128), default="TBA", nullable=False)
    slot_code: Mapped[str] = mapped_column(String(32), nullable=False)
    slot_label: Mapped[str] = mapped_column(String(64), nullable=False)
    start_time: Mapped[str] = mapped_column(String(8), nullable=False)
    end_time: Mapped[str] = mapped_column(String(8), nullable=False)
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    section_label: Mapped[str] = mapped_column(String(128), nullable=False)
    student_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    schedule: Mapped[Schedule] = relationship(back_populates="sessions")
    section_links: Mapped[list[ScheduledSessionSection]] = relationship(
        back_populates="session", cascade="all, delete-orphan"
    )


class ScheduledSessionSection(Base):
    """Links a scheduled class session to each participating section (supports combined classes)."""

    __tablename__ = "scheduled_session_sections"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = mapped_column(
        ForeignKey("scheduled_sessions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    section_id: Mapped[int | None] = mapped_column(ForeignKey("sections.id", ondelete="SET NULL"), nullable=True)
    section_name: Mapped[str] = mapped_column(String(64), nullable=False)
    year: Mapped[int] = mapped_column(Integer, nullable=False)

    session: Mapped[ScheduledSession] = relationship(back_populates="section_links")


class ChangeRequest(Base):
    """Teacher request to change a published scheduled session."""

    __tablename__ = "change_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    teacher_id: Mapped[int] = mapped_column(ForeignKey("teachers.id", ondelete="CASCADE"), nullable=False, index=True)
    session_id: Mapped[int] = mapped_column(
        ForeignKey("scheduled_sessions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    request_type: Mapped[str] = mapped_column(String(16), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    target_day: Mapped[str | None] = mapped_column(String(16), nullable=True)
    target_time_slot_id: Mapped[int | None] = mapped_column(
        ForeignKey("time_slots.id", ondelete="SET NULL"), nullable=True
    )
    target_room_id: Mapped[int | None] = mapped_column(
        ForeignKey("rooms.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(16), default="pending", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Announcement(Base):
    """Department-wide or targeted message shown in the admin shell or public portal."""

    __tablename__ = "announcements"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    audience: Mapped[str] = mapped_column(String(24), nullable=False)
    audience_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    audience_section_id: Mapped[int | None] = mapped_column(
        ForeignKey("sections.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AuditLog(Base):
    """Immutable record of successful admin mutations."""

    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    actor_name: Mapped[str] = mapped_column(String(128), nullable=False)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    entity_id: Mapped[str] = mapped_column(String(64), nullable=False)
    summary: Mapped[str] = mapped_column(String(500), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ScheduleSnapshot(Base):
    """Immutable JSON copy of one schedule's sessions for manual restore."""

    __tablename__ = "schedule_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    schedule_id: Mapped[int] = mapped_column(
        ForeignKey("schedules.id", ondelete="CASCADE"), nullable=False, index=True
    )
    label: Mapped[str] = mapped_column(String(160), nullable=False)
    sessions_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
