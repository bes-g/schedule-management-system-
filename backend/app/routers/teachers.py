"""Teacher management, availability windows, daily hour limits, and course/section assignment APIs."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.models import AdminAccount, Course, CourseAssignment, Section, Teacher, TeacherCredential
from app.schemas import (
    TeacherAssignmentInput,
    TeacherAssignmentOut,
    TeacherCreate,
    TeacherOut,
    TeacherUpdate,
)
from app.security import hash_password, require_admin
from app.services.schedule_state import mark_schedules_stale
from app.services.seed_service import DEFAULT_TEACHER_AVAILABILITY

router = APIRouter(prefix="/api/teachers", tags=["teachers"])


def _parse_availability(raw: str) -> dict[str, list[str]]:
    try:
        parsed = json.loads(raw or "{}")
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        return {}


def _teacher_to_out(t: Teacher) -> TeacherOut:
    assignments_out = [
        TeacherAssignmentOut(
            id=a.id,
            course_id=a.course_id,
            course_code=a.course.code if a.course else "",
            course_title=a.course.title if a.course else "",
            year=a.course.year if a.course else 0,
            semester=a.course.semester if a.course else 0,
            section_id=a.section_id,
            section_name=a.section.name if a.section else "",
            combine_group=a.combine_group,
        )
        for a in t.assignments
    ]
    return TeacherOut(
        id=t.id,
        name=t.name,
        email=t.email,
        max_hours_per_day=t.max_hours_per_day,
        availability=_parse_availability(t.availability_json),
        is_preset=t.is_preset,
        is_active=t.is_active,
        notes=t.notes,
        assignments=assignments_out,
    )


def _sync_teacher_assignments(
    db: Session,
    teacher: Teacher,
    assignments: list[TeacherAssignmentInput],
) -> None:
    # Clear existing assignments held by this teacher, then apply new list
    db.query(CourseAssignment).filter(CourseAssignment.teacher_id == teacher.id).delete()
    db.flush()

    for item in assignments:
        course = db.get(Course, item.course_id)
        section = db.get(Section, item.section_id)
        if not course or not section:
            raise HTTPException(status_code=400, detail="Invalid course or section in teacher assignment.")
        existing = db.scalar(
            select(CourseAssignment).where(
                CourseAssignment.course_id == item.course_id,
                CourseAssignment.section_id == item.section_id,
            )
        )
        if existing:
            existing.teacher_id = teacher.id
            if item.combine_group is not None:
                existing.combine_group = item.combine_group
        else:
            db.add(
                CourseAssignment(
                    course_id=item.course_id,
                    section_id=item.section_id,
                    teacher_id=teacher.id,
                    combine_group=item.combine_group,
                )
            )


@router.get("", response_model=list[TeacherOut])
def list_teachers(
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[TeacherOut]:
    """List all teachers with availability, daily cap, and course/section assignments."""
    teachers = db.scalars(
        select(Teacher)
        .options(
            selectinload(Teacher.assignments).selectinload(CourseAssignment.course),
            selectinload(Teacher.assignments).selectinload(CourseAssignment.section),
        )
        .order_by(Teacher.is_preset.desc(), Teacher.name)
    ).all()
    return [_teacher_to_out(t) for t in teachers]


@router.post("", response_model=TeacherOut, status_code=status.HTTP_201_CREATED)
def create_teacher(
    payload: TeacherCreate,
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> TeacherOut:
    """Create a new teacher profile with availability and optional course/section assignments."""
    name = payload.name.strip()
    email = payload.email.strip().casefold() if payload.email else None
    if db.scalar(select(Teacher).where(Teacher.name == name)):
        raise HTTPException(status_code=409, detail=f"Teacher '{name}' already exists.")
    if payload.password and not email:
        raise HTTPException(status_code=400, detail="An email is required when setting a teacher password.")
    if email and db.scalar(select(Teacher).where(func.lower(Teacher.email) == email)):
        raise HTTPException(status_code=409, detail="A teacher with this email already exists.")
    avail = payload.availability if payload.availability is not None else DEFAULT_TEACHER_AVAILABILITY
    teacher = Teacher(
        name=name,
        email=email,
        max_hours_per_day=payload.max_hours_per_day,
        availability_json=json.dumps(avail),
        is_preset=False,
        is_active=payload.is_active,
        notes=payload.notes,
    )
    db.add(teacher)
    db.flush()

    if payload.password:
        db.add(TeacherCredential(teacher_id=teacher.id, password_hash=hash_password(payload.password)))

    if payload.assignments:
        _sync_teacher_assignments(db, teacher, payload.assignments)

    mark_schedules_stale(db, f"Teacher '{name}' added.")
    db.commit()
    return _load_teacher_out(db, teacher.id)


def _load_teacher_out(db: Session, teacher_id: int) -> TeacherOut:
    teacher = db.scalar(
        select(Teacher)
        .where(Teacher.id == teacher_id)
        .options(
            selectinload(Teacher.assignments).selectinload(CourseAssignment.course),
            selectinload(Teacher.assignments).selectinload(CourseAssignment.section),
        )
    )
    if not teacher:
        raise HTTPException(status_code=404, detail="Teacher not found.")
    return _teacher_to_out(teacher)


@router.patch("/{teacher_id}", response_model=TeacherOut)
def update_teacher(
    teacher_id: int,
    payload: TeacherUpdate,
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> TeacherOut:
    """Update a teacher's name, availability, max daily hours, or active state."""
    teacher = db.get(Teacher, teacher_id)
    if not teacher:
        raise HTTPException(status_code=404, detail="Teacher not found.")
    if payload.name is not None:
        new_name = payload.name.strip()
        dup = db.scalar(select(Teacher).where(Teacher.name == new_name, Teacher.id != teacher_id))
        if dup:
            raise HTTPException(status_code=409, detail=f"Teacher '{new_name}' already exists.")
        teacher.name = new_name
    if payload.email is not None:
        email = payload.email.strip().casefold()
        duplicate_email = db.scalar(
            select(Teacher).where(func.lower(Teacher.email) == email, Teacher.id != teacher_id)
        )
        if duplicate_email:
            raise HTTPException(status_code=409, detail="A teacher with this email already exists.")
        teacher.email = email
    if payload.password is not None:
        if not teacher.email:
            raise HTTPException(status_code=400, detail="An email is required when setting a teacher password.")
        credential = db.get(TeacherCredential, teacher_id)
        if credential:
            credential.password_hash = hash_password(payload.password)
        else:
            db.add(TeacherCredential(teacher_id=teacher_id, password_hash=hash_password(payload.password)))
    if payload.max_hours_per_day is not None:
        teacher.max_hours_per_day = payload.max_hours_per_day
    if payload.availability is not None:
        teacher.availability_json = json.dumps(payload.availability)
    if payload.is_active is not None:
        teacher.is_active = payload.is_active
    if payload.notes is not None:
        teacher.notes = payload.notes

    mark_schedules_stale(db, f"Teacher '{teacher.name}' settings updated.")
    db.commit()
    return _load_teacher_out(db, teacher_id)


@router.put("/{teacher_id}/assignments", response_model=TeacherOut)
def replace_teacher_assignments(
    teacher_id: int,
    assignments: list[TeacherAssignmentInput],
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> TeacherOut:
    """Replace the course & section assignments belonging to a teacher."""
    teacher = db.get(Teacher, teacher_id)
    if not teacher:
        raise HTTPException(status_code=404, detail="Teacher not found.")
    _sync_teacher_assignments(db, teacher, assignments)
    mark_schedules_stale(db, f"Assignments updated for teacher '{teacher.name}'.")
    db.commit()
    return _load_teacher_out(db, teacher_id)


@router.delete("/{teacher_id}")
def delete_teacher(
    teacher_id: int,
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Delete a teacher profile (historical schedule snapshots remain intact)."""
    teacher = db.get(Teacher, teacher_id)
    if not teacher:
        raise HTTPException(status_code=404, detail="Teacher not found.")
    name = teacher.name
    db.query(CourseAssignment).filter(CourseAssignment.teacher_id == teacher_id).update(
        {CourseAssignment.teacher_id: None}
    )
    db.delete(teacher)
    mark_schedules_stale(db, f"Teacher '{name}' removed.")
    db.commit()
    return {"message": f"Deleted teacher '{name}'."}
