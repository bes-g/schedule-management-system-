"""Pydantic request and response schemas across all scheduler APIs."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator


# --- Auth ---

class LoginRequest(BaseModel):
    password: str = Field(..., min_length=1)


class ChangePasswordRequest(BaseModel):
    old_password: str = Field(..., min_length=1)
    new_password: str = Field(..., min_length=4, max_length=128)


class AuthStatusResponse(BaseModel):
    authenticated: bool
    username: str | None = None
    role: Literal["admin", "teacher"] | None = None


class TeacherLoginRequest(BaseModel):
    teacher_name: str = Field(..., min_length=1, max_length=128)
    password: str = Field(..., min_length=1)


class TeacherPasswordRequest(BaseModel):
    password: str = Field(..., min_length=4, max_length=128)


# --- Time Slots & Settings ---

class TimeSlotSummary(BaseModel):
    id: int
    code: str
    label: str
    half_day: str
    start_time: str
    end_time: str
    duration_minutes: int
    is_extended_exception: bool
    is_active: bool
    sort_order: int = 0


class TimeSlotCreate(BaseModel):
    code: str = Field(..., min_length=1, max_length=32)
    label: str = Field(..., min_length=1, max_length=64)
    half_day: str = Field(..., pattern="^(morning|afternoon)$")
    start_time: str = Field(..., pattern=r"^\d{2}:\d{2}$")
    end_time: str = Field(..., pattern=r"^\d{2}:\d{2}$")
    is_extended_exception: bool = False
    is_active: bool = True
    sort_order: int = 10


class TimeSlotUpdate(BaseModel):
    label: str | None = Field(default=None, min_length=1, max_length=64)
    half_day: str | None = Field(default=None, pattern="^(morning|afternoon)$")
    start_time: str | None = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    end_time: str | None = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    is_extended_exception: bool | None = None
    is_active: bool | None = None
    sort_order: int | None = None


class EctsRuleSchema(BaseModel):
    weekly_hours: float = Field(..., gt=0, le=20)
    blocks: list[str] = Field(..., min_length=1)


class GeneralSettingsUpdate(BaseModel):
    working_days: list[str] = Field(..., min_length=1)
    lunch_window: dict[str, str]
    academic_year: int = Field(..., ge=2000, le=2100)
    semester: int = Field(..., ge=1, le=2)
    auto_combine_sections: bool = True
    setup_completed: bool | None = None


class SettingsResponse(BaseModel):
    working_days: list[str]
    lunch_window: dict[str, str]
    ects_mapping: dict[str, EctsRuleSchema]
    academic_year: int
    semester: int
    auto_combine_sections: bool
    setup_completed: bool
    time_slots: list[TimeSlotSummary]


# --- Rooms & Room Types ---

class RoomTypeOut(BaseModel):
    id: int
    slug: str
    display_name: str
    description: str | None = None
    color: str
    is_preset: bool


class RoomTypeCreate(BaseModel):
    slug: str = Field(..., min_length=1, max_length=64)
    display_name: str = Field(..., min_length=1, max_length=100)
    description: str | None = None
    color: str = "#6366f1"


class RoomOut(BaseModel):
    id: int
    name: str
    room_type: str
    capacity: int
    is_active: bool
    is_preset: bool
    notes: str | None = None


class RoomCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=64)
    room_type: str = Field(..., min_length=1, max_length=64)
    capacity: int = Field(..., ge=1, le=1000)
    is_active: bool = True
    notes: str | None = None


class RoomUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=64)
    room_type: str | None = Field(default=None, min_length=1, max_length=64)
    capacity: int | None = Field(default=None, ge=1, le=1000)
    is_active: bool | None = None
    notes: str | None = None


class RoomsListResponse(BaseModel):
    rooms: list[RoomOut]
    room_types: list[RoomTypeOut]


# --- Courses & Excel Import ---

class CourseAssignmentBrief(BaseModel):
    id: int
    section_id: int
    section_name: str
    teacher_id: int | None = None
    teacher_name: str | None = None
    combine_group: str | None = None


class CourseOut(BaseModel):
    id: int
    year: int
    semester: int
    code: str
    title: str
    ects: int
    required_room_type: str
    elective_stream: str | None = None
    allow_extended_block: bool
    color: str
    is_active: bool
    notes: str | None = None
    assignments: list[CourseAssignmentBrief] = Field(default_factory=list)


class CourseCreate(BaseModel):
    year: int = Field(..., ge=1, le=7)
    semester: int = Field(..., ge=1, le=2)
    code: str = Field(..., min_length=1, max_length=64)
    title: str = Field(..., min_length=1, max_length=255)
    ects: int = Field(..., ge=1, le=40)
    required_room_type: str = "general"
    elective_stream: str | None = None
    allow_extended_block: bool = False
    color: str | None = None
    is_active: bool = True
    notes: str | None = None


class CourseUpdate(BaseModel):
    year: int | None = Field(default=None, ge=1, le=7)
    semester: int | None = Field(default=None, ge=1, le=2)
    code: str | None = Field(default=None, min_length=1, max_length=64)
    title: str | None = Field(default=None, min_length=1, max_length=255)
    ects: int | None = Field(default=None, ge=1, le=40)
    required_room_type: str | None = None
    elective_stream: str | None = None
    allow_extended_block: bool | None = None
    color: str | None = None
    is_active: bool | None = None
    notes: str | None = None


class ImportIssueOut(BaseModel):
    row_number: int
    severity: str
    field: str
    message: str


class PreviewCourseRowOut(BaseModel):
    row_number: int
    year: int
    semester: int
    elective_stream: str | None = None
    code: str
    title: str
    ects: int
    required_room_type: str
    teacher_name: str | None = None
    color: str


class ExcelPreviewResponse(BaseModel):
    total_non_empty_rows: int
    valid_rows_count: int
    error_count: int
    warning_count: int
    issues: list[ImportIssueOut]
    rows: list[PreviewCourseRowOut]


class ExcelCommitResponse(BaseModel):
    mode: str
    imported_count: int
    updated_count: int
    skipped_count: int
    created_teachers: list[str]
    warnings: list[ImportIssueOut]


# --- Teachers ---

class TeacherAssignmentInput(BaseModel):
    course_id: int
    section_id: int
    combine_group: str | None = None


class TeacherAssignmentOut(BaseModel):
    id: int
    course_id: int
    course_code: str
    course_title: str
    year: int
    semester: int
    section_id: int
    section_name: str
    combine_group: str | None = None


class TeacherOut(BaseModel):
    id: int
    name: str
    email: str | None = None
    max_hours_per_day: float
    availability: dict[str, list[str]]
    is_preset: bool
    is_active: bool
    notes: str | None = None
    assignments: list[TeacherAssignmentOut] = Field(default_factory=list)


class TeacherCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    email: str | None = None
    max_hours_per_day: float = Field(default=6.0, ge=1.0, le=12.0)
    availability: dict[str, list[str]] | None = None
    is_active: bool = True
    notes: str | None = None
    assignments: list[TeacherAssignmentInput] = Field(default_factory=list)


class TeacherUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    email: str | None = None
    max_hours_per_day: float | None = Field(default=None, ge=1.0, le=12.0)
    availability: dict[str, list[str]] | None = None
    is_active: bool | None = None
    notes: str | None = None


# --- Sections ---

class SectionOut(BaseModel):
    id: int
    year: int
    name: str
    stream: str | None = None
    student_count: int
    is_active: bool
    sort_order: int


class SectionCreate(BaseModel):
    year: int = Field(..., ge=1, le=7)
    name: str = Field(..., min_length=1, max_length=64)
    stream: str | None = None
    student_count: int = Field(..., ge=0, le=500)
    is_active: bool = True


class SectionUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=64)
    stream: str | None = None
    student_count: int | None = Field(default=None, ge=0, le=500)
    is_active: bool | None = None


class CombineGroupSetRequest(BaseModel):
    course_id: int
    section_ids: list[int] = Field(..., min_length=1)
    combine_group: str | None = None


class MutationWarningResponse(BaseModel):
    message: str
    stale_schedules_count: int = 0


# --- Dashboard & Public ---

class DashboardSummaryResponse(BaseModel):
    total_rooms: int
    active_rooms: int
    rooms_by_type: dict[str, int]
    total_courses: int
    scheduled_courses: int
    total_teachers: int
    active_sections: int
    total_students: int
    saved_schedules_count: int
    stale_schedules_count: int = 0
    published_schedule_id: int | None
    academic_year: int
    semester: int
    working_days: list[str]
    ects_mapping: dict[str, Any]
    time_slots: list[TimeSlotSummary]
    setup_completed: bool


class PublishedSessionOut(BaseModel):
    id: int
    teacher_id: int | None = None
    room_id: int | None = None
    time_slot_id: int | None = None
    day: str
    slot_code: str
    slot_label: str
    start_time: str
    end_time: str
    course_code: str
    course_title: str
    course_color: str
    room_name: str
    room_type: str
    teacher_name: str
    year: int
    section_label: str
    student_count: int
    is_locked: bool = False


class TeacherWeekResponse(BaseModel):
    found: bool
    schedule_id: int | None = None
    name: str | None = None
    academic_year: int | None = None
    semester: int | None = None
    working_days: list[str] = Field(default_factory=list)
    time_slots: list[TimeSlotSummary] = Field(default_factory=list)
    lunch_window: dict[str, str] = Field(default_factory=dict)
    sessions: list[PublishedSessionOut] = Field(default_factory=list)
    rooms: list[RoomOut] = Field(default_factory=list)


class ChangeRequestCreate(BaseModel):
    session_id: int = Field(..., gt=0)
    request_type: Literal["reschedule", "swap_room", "cancel", "makeup"]
    reason: str = Field(..., min_length=1, max_length=2000)
    target_day: str | None = Field(default=None, min_length=1, max_length=16)
    target_time_slot_id: int | None = Field(default=None, gt=0)
    target_room_id: int | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def validate_request(self) -> "ChangeRequestCreate":
        if not self.reason.strip():
            raise ValueError("A reason is required.")
        if self.request_type != "cancel" and not all(
            (self.target_day, self.target_time_slot_id, self.target_room_id)
        ):
            raise ValueError("A target day, time slot, and room are required.")
        return self


class ChangeRequestOut(BaseModel):
    id: int
    teacher_id: int
    session_id: int
    request_type: str
    reason: str
    target_day: str | None
    target_time_slot_id: int | None
    target_room_id: int | None
    status: str
    created_at: datetime


class PublishedScheduleResponse(BaseModel):
    found: bool
    schedule_id: int | None = None
    name: str | None = None
    academic_year: int | None = None
    semester: int | None = None
    updated_at: datetime | None = None
    working_days: list[str] = Field(default_factory=list)
    time_slots: list[TimeSlotSummary] = Field(default_factory=list)
    lunch_window: dict[str, str] = Field(default_factory=dict)
    sessions: list[PublishedSessionOut] = Field(default_factory=list)


class AnnouncementCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=160)
    body: str = Field(..., min_length=1, max_length=5000)
    audience: Literal["everyone", "public", "admin", "teacher", "year", "section"]
    year: int | None = Field(default=None, ge=1, le=7)
    section_id: int | None = Field(default=None, gt=0)


class AnnouncementOut(BaseModel):
    id: int
    title: str
    body: str
    audience: str
    audience_year: int | None = None
    audience_section_id: int | None = None
    created_at: datetime


class AuditLogOut(BaseModel):
    id: int
    actor_name: str
    action: str
    entity_type: str
    entity_id: str
    summary: str
    created_at: datetime
