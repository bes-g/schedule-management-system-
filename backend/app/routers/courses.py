"""Curriculum management, single-course edits, and Excel preview/import/export endpoints."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.models import AdminAccount, Course, CourseAssignment, RoomType, Section, Teacher
from app.routers.rooms import ensure_room_type
from app.schemas import (
    CourseAssignmentBrief,
    CourseCreate,
    CourseOut,
    CourseUpdate,
    ExcelCommitResponse,
    ExcelPreviewResponse,
    ImportIssueOut,
    PreviewCourseRowOut,
)
from app.security import require_admin
from app.services.excel_service import (
    export_courses_workbook,
    normalize_text,
    parse_curriculum_workbook,
    pick_course_color,
)
from app.services.schedule_state import mark_schedules_stale
from app.services.audit_service import record_audit
from app.services.seed_service import DEFAULT_TEACHER_AVAILABILITY

router = APIRouter(prefix="/api/courses", tags=["courses"])


def _course_to_out(course: Course) -> CourseOut:
    assignments = [
        CourseAssignmentBrief(
            id=a.id,
            section_id=a.section_id,
            section_name=a.section.name if a.section else "",
            teacher_id=a.teacher_id,
            teacher_name=a.teacher.name if a.teacher else None,
            combine_group=a.combine_group,
        )
        for a in course.assignments
    ]
    return CourseOut(
        id=course.id,
        year=course.year,
        semester=course.semester,
        code=course.code,
        title=course.title,
        ects=course.ects,
        required_room_type=course.required_room_type,
        elective_stream=course.elective_stream,
        allow_extended_block=course.allow_extended_block,
        color=course.color,
        is_active=course.is_active,
        notes=course.notes,
        assignments=assignments,
    )


@router.get("", response_model=list[CourseOut])
def list_courses(
    year: int | None = None,
    semester: int | None = None,
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[CourseOut]:
    """List curriculum courses with optional year/semester filtering."""
    stmt = (
        select(Course)
        .options(
            selectinload(Course.assignments).selectinload(CourseAssignment.section),
            selectinload(Course.assignments).selectinload(CourseAssignment.teacher),
        )
        .order_by(Course.year, Course.semester, Course.elective_stream, Course.code)
    )
    if year is not None:
        stmt = stmt.where(Course.year == year)
    if semester is not None:
        stmt = stmt.where(Course.semester == semester)
    courses = db.scalars(stmt).all()
    return [_course_to_out(c) for c in courses]


@router.post("", response_model=CourseOut, status_code=status.HTTP_201_CREATED)
def create_course(
    payload: CourseCreate,
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> CourseOut:
    """Create a single course manually."""
    code, _ = normalize_text(payload.code)
    title, _ = normalize_text(payload.title)
    stream = payload.elective_stream.strip().lower() if payload.elective_stream else None
    dup = db.scalar(
        select(Course).where(
            Course.year == payload.year,
            Course.semester == payload.semester,
            Course.code == code,
            Course.elective_stream == stream,
        )
    )
    if dup:
        raise HTTPException(status_code=409, detail="Course already exists for this year/semester/stream.")
    rtype = "none" if payload.required_room_type.strip().lower() == "none" else ensure_room_type(db, payload.required_room_type)
    course = Course(
        year=payload.year,
        semester=payload.semester,
        code=code,
        title=title,
        ects=payload.ects,
        required_room_type=rtype,
        elective_stream=stream,
        allow_extended_block=payload.allow_extended_block,
        color=payload.color or pick_course_color(code),
        is_active=payload.is_active,
        notes=payload.notes,
    )
    db.add(course)
    db.flush()
    record_audit(db, _admin.username, "create", "course", course.id, f"Created course '{code} - {title}'.")
    mark_schedules_stale(db, f"Course '{code}' added.", semester=course.semester)
    db.commit()
    db.refresh(course)
    return _course_to_out(course)


@router.patch("/{course_id}", response_model=CourseOut)
def update_course(
    course_id: int,
    payload: CourseUpdate,
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> CourseOut:
    """Apply small manual edits to a single course."""
    course = db.scalar(
        select(Course)
        .where(Course.id == course_id)
        .options(
            selectinload(Course.assignments).selectinload(CourseAssignment.section),
            selectinload(Course.assignments).selectinload(CourseAssignment.teacher),
        )
    )
    if not course:
        raise HTTPException(status_code=404, detail="Course not found.")

    if payload.year is not None:
        course.year = payload.year
    if payload.semester is not None:
        course.semester = payload.semester
    if payload.code is not None:
        course.code = normalize_text(payload.code)[0]
    if payload.title is not None:
        course.title = normalize_text(payload.title)[0]
    if payload.ects is not None:
        course.ects = payload.ects
    if payload.required_room_type is not None:
        raw_rt = payload.required_room_type.strip().lower()
        course.required_room_type = "none" if raw_rt == "none" else ensure_room_type(db, raw_rt)
    if payload.elective_stream is not None:
        course.elective_stream = payload.elective_stream.strip().lower() or None
    if payload.allow_extended_block is not None:
        course.allow_extended_block = payload.allow_extended_block
    if payload.color is not None:
        course.color = payload.color
    if payload.is_active is not None:
        course.is_active = payload.is_active
    if payload.notes is not None:
        course.notes = payload.notes
    record_audit(db, _admin.username, "update", "course", course.id, f"Updated course '{course.code}'.")

    mark_schedules_stale(db, f"Course '{course.code}' modified.", semester=course.semester)
    db.commit()
    db.refresh(course)
    return _course_to_out(course)


@router.delete("/{course_id}")
def delete_course(
    course_id: int,
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Delete a course from the curriculum."""
    course = db.get(Course, course_id)
    if not course:
        raise HTTPException(status_code=404, detail="Course not found.")
    code = course.code
    sem = course.semester
    db.delete(course)
    record_audit(db, _admin.username, "delete", "course", course.id, f"Deleted course '{code}'.")
    mark_schedules_stale(db, f"Course '{code}' removed.", semester=sem)
    db.commit()
    return {"message": f"Deleted course '{code}'."}


@router.post("/import/preview", response_model=ExcelPreviewResponse)
async def preview_excel_import(
    file: UploadFile = File(...),
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ExcelPreviewResponse:
    """Parse and validate an uploaded .xlsx curriculum file without writing to the database."""
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    known_types = {rt.slug for rt in db.scalars(select(RoomType)).all()}
    try:
        parsed = parse_curriculum_workbook(content, known_room_types=known_types)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not read Excel workbook: {exc}") from exc

    return ExcelPreviewResponse(
        total_non_empty_rows=parsed.total_non_empty_rows,
        valid_rows_count=len(parsed.rows),
        error_count=parsed.error_count,
        warning_count=parsed.warning_count,
        issues=[
            ImportIssueOut(
                row_number=i.row_number,
                severity=i.severity,
                field=i.field,
                message=i.message,
            )
            for i in parsed.issues
        ],
        rows=[
            PreviewCourseRowOut(
                row_number=r.row_number,
                year=r.year,
                semester=r.semester,
                elective_stream=r.elective_stream,
                code=r.code,
                title=r.title,
                ects=r.ects,
                required_room_type=r.required_room_type,
                teacher_name=r.teacher_name,
                color=r.color,
            )
            for r in parsed.rows
        ],
    )


@router.post("/import/commit", response_model=ExcelCommitResponse)
async def commit_excel_import(
    file: UploadFile = File(...),
    mode: str = Form("merge"),  # "replace" | "merge"
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ExcelCommitResponse:
    """Import validated courses from an uploaded .xlsx workbook in replace or merge mode."""
    if mode not in ("replace", "merge"):
        raise HTTPException(status_code=400, detail="Import mode must be 'replace' or 'merge'.")

    content = await file.read()
    known_types = {rt.slug for rt in db.scalars(select(RoomType)).all()}
    try:
        parsed = parse_curriculum_workbook(content, known_room_types=known_types)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not read Excel workbook: {exc}") from exc

    if parsed.error_count > 0:
        raise HTTPException(
            status_code=400,
            detail=f"Excel validation failed with {parsed.error_count} error(s). Fix errors in preview first.",
        )

    if mode == "replace":
        db.query(CourseAssignment).delete()
        db.query(Course).delete()
        db.flush()

    teachers_map = {t.name.lower(): t for t in db.scalars(select(Teacher)).all()}
    sections = db.scalars(select(Section)).all()
    created_teachers: list[str] = []
    imported_count = 0
    updated_count = 0

    for row in parsed.rows:
        rtype = "none" if row.required_room_type == "none" else ensure_room_type(db, row.required_room_type)
        existing = db.scalar(
            select(Course).where(
                Course.year == row.year,
                Course.semester == row.semester,
                Course.code == row.code,
                Course.elective_stream == row.elective_stream,
            )
        )
        if existing:
            existing.title = row.title
            existing.ects = row.ects
            existing.required_room_type = rtype
            existing.color = row.color
            course = existing
            updated_count += 1
        else:
            course = Course(
                year=row.year,
                semester=row.semester,
                code=row.code,
                title=row.title,
                ects=row.ects,
                required_room_type=rtype,
                elective_stream=row.elective_stream,
                allow_extended_block=False,
                color=row.color,
                is_active=True,
            )
            db.add(course)
            db.flush()
            imported_count += 1

        if row.teacher_name:
            t_key = row.teacher_name.lower()
            teacher = teachers_map.get(t_key)
            if not teacher:
                teacher = Teacher(
                    name=row.teacher_name,
                    max_hours_per_day=6.0,
                    availability_json=json.dumps(DEFAULT_TEACHER_AVAILABILITY),
                    is_preset=False,
                    is_active=True,
                )
                db.add(teacher)
                db.flush()
                teachers_map[t_key] = teacher
                created_teachers.append(row.teacher_name)

            matching_sections = [
                sec
                for sec in sections
                if sec.year == course.year
                and (course.elective_stream is None or sec.stream == course.elective_stream)
            ]
            for sec in matching_sections:
                existing_assign = db.scalar(
                    select(CourseAssignment).where(
                        CourseAssignment.course_id == course.id,
                        CourseAssignment.section_id == sec.id,
                    )
                )
                if existing_assign:
                    existing_assign.teacher_id = teacher.id
                else:
                    db.add(
                        CourseAssignment(
                            course_id=course.id,
                            section_id=sec.id,
                            teacher_id=teacher.id,
                        )
                    )

    mark_schedules_stale(db, f"Curriculum updated via Excel ({mode} import).")
    db.commit()

    return ExcelCommitResponse(
        mode=mode,
        imported_count=imported_count,
        updated_count=updated_count,
        skipped_count=0,
        created_teachers=created_teachers,
        warnings=[
            ImportIssueOut(
                row_number=i.row_number,
                severity=i.severity,
                field=i.field,
                message=i.message,
            )
            for i in parsed.issues
            if i.severity == "warning"
        ],
    )


@router.get("/export")
def download_courses_excel(
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Response:
    """Download the current curriculum and assigned teacher names as an .xlsx workbook."""
    courses = db.scalars(
        select(Course)
        .options(selectinload(Course.assignments).selectinload(CourseAssignment.teacher))
        .order_by(Course.year, Course.semester, Course.elective_stream, Course.code)
    ).all()

    payload_rows = []
    for c in courses:
        teacher_names = sorted({a.teacher.name for a in c.assignments if a.teacher is not None})
        payload_rows.append(
            {
                "year": c.year,
                "semester": c.semester,
                "elective_stream": c.elective_stream,
                "code": c.code,
                "title": c.title,
                "ects": c.ects,
                "required_room_type": c.required_room_type,
                "teacher_name": ", ".join(teacher_names) if teacher_names else None,
            }
        )

    xlsx_bytes = export_courses_workbook(payload_rows)
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="curriculum_subjects.xlsx"'},
    )
