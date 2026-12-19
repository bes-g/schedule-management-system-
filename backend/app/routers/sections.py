"""Adjustable sections, upper-year streams, student counts, and section-combining APIs."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AdminAccount, Course, CourseAssignment, Section
from app.schemas import (
    CombineGroupSetRequest,
    SectionCreate,
    SectionOut,
    SectionUpdate,
)
from app.security import require_admin
from app.services.schedule_state import mark_schedules_stale
from app.services.audit_service import record_audit

router = APIRouter(prefix="/api/sections", tags=["sections"])


def _section_to_out(s: Section) -> SectionOut:
    return SectionOut(
        id=s.id,
        year=s.year,
        name=s.name,
        stream=s.stream,
        student_count=s.student_count,
        is_active=s.is_active,
        sort_order=s.sort_order,
    )


@router.get("", response_model=list[SectionOut])
def list_sections(
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[SectionOut]:
    """Return all academic sections sorted by year and sort order."""
    sections = db.scalars(
        select(Section).order_by(Section.year, Section.sort_order, Section.name)
    ).all()
    return [_section_to_out(s) for s in sections]


@router.post("", response_model=dict, status_code=status.HTTP_201_CREATED)
def create_section(
    payload: SectionCreate,
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    """Add a section or stream to a year and flag saved schedules as needing regeneration."""
    name = payload.name.strip()
    stream = payload.stream.strip().lower() if payload.stream else None
    dup = db.scalar(select(Section).where(Section.year == payload.year, Section.name == name))
    if dup:
        raise HTTPException(
            status_code=409,
            detail=f"Section '{name}' already exists in Year {payload.year}.",
        )
    max_order = (
        db.scalar(
            select(Section.sort_order)
            .where(Section.year == payload.year)
            .order_by(Section.sort_order.desc())
            .limit(1)
        )
        or 0
    )
    sec = Section(
        year=payload.year,
        name=name,
        stream=stream,
        student_count=payload.student_count,
        is_active=payload.is_active,
        sort_order=max_order + 1,
    )
    db.add(sec)
    db.flush()
    record_audit(db, _admin.username, "create", "section", sec.id, f"Added Year {sec.year} section '{sec.name}'.")
    stale_count = mark_schedules_stale(
        db, f"Section '{name}' added to Year {payload.year}. Regenerate to include it."
    )
    db.commit()
    db.refresh(sec)
    return {"section": _section_to_out(sec).model_dump(), "stale_schedules_count": stale_count}


@router.patch("/{section_id}", response_model=dict)
def update_section(
    section_id: int,
    payload: SectionUpdate,
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    """Update section name, student count, stream, or active status safely."""
    sec = db.get(Section, section_id)
    if not sec:
        raise HTTPException(status_code=404, detail="Section not found.")
    if payload.name is not None:
        new_name = payload.name.strip()
        dup = db.scalar(
            select(Section).where(
                Section.year == sec.year,
                Section.name == new_name,
                Section.id != section_id,
            )
        )
        if dup:
            raise HTTPException(status_code=409, detail=f"Section '{new_name}' already exists in Year {sec.year}.")
        sec.name = new_name
    if payload.stream is not None:
        sec.stream = payload.stream.strip().lower() or None
    if payload.student_count is not None:
        sec.student_count = payload.student_count
    if payload.is_active is not None:
        sec.is_active = payload.is_active
    record_audit(db, _admin.username, "update", "section", sec.id, f"Updated Year {sec.year} section '{sec.name}'.")

    stale_count = mark_schedules_stale(
        db, f"Year {sec.year} section '{sec.name}' updated. Regenerate to apply changes."
    )
    db.commit()
    db.refresh(sec)
    return {"section": _section_to_out(sec).model_dump(), "stale_schedules_count": stale_count}


@router.delete("/{section_id}", response_model=dict)
def delete_section(
    section_id: int,
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    """Delete a section without corrupting saved schedule snapshots, warning if schedules exist."""
    sec = db.get(Section, section_id)
    if not sec:
        raise HTTPException(status_code=404, detail="Section not found.")
    label = f"Year {sec.year} Section {sec.name}"
    section_id = sec.id
    db.delete(sec)
    record_audit(db, _admin.username, "delete", "section", section_id, f"Deleted {label}.")
    stale_count = mark_schedules_stale(
        db, f"{label} deleted. Saved schedules remain viewable; regenerate for an updated timetable."
    )
    db.commit()
    return {
        "message": f"Deleted {label}.",
        "stale_schedules_count": stale_count,
    }


@router.put("/combine-groups")
def set_combine_group(
    payload: CombineGroupSetRequest,
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    """Explicitly link or unlink sections to share a room, teacher, and slot for a course."""
    course = db.get(Course, payload.course_id)
    if not course:
        raise HTTPException(status_code=404, detail="Course not found.")

    group_key = payload.combine_group.strip() if payload.combine_group else None
    for sec_id in payload.section_ids:
        sec = db.get(Section, sec_id)
        if not sec or sec.year != course.year:
            raise HTTPException(
                status_code=400,
                detail=f"Section {sec_id} does not belong to Year {course.year}.",
            )
        assign = db.scalar(
            select(CourseAssignment).where(
                CourseAssignment.course_id == course.id,
                CourseAssignment.section_id == sec.id,
            )
        )
        if assign:
            assign.combine_group = group_key
        else:
            db.add(
                CourseAssignment(
                    course_id=course.id,
                    section_id=sec.id,
                    teacher_id=None,
                    combine_group=group_key,
                )
            )
    stale_count = mark_schedules_stale(db, f"Section combination updated for {course.code}.")
    db.commit()
    return {"message": "Combine group updated.", "stale_schedules_count": stale_count}
