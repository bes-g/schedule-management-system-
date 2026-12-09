"""Named semester records. Activation updates the year and term the rest of the app already reads."""

from __future__ import annotations

import json
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AdminAccount, AppSetting, Semester
from app.schemas import SemesterCreate, SemesterOut, SemesterUpdate
from app.security import require_admin

router = APIRouter(prefix="/api/semesters", tags=["semesters"])


def _check_dates(start: date | None, end: date | None) -> None:
    if start is not None and end is not None and end < start:
        raise HTTPException(status_code=400, detail="End date cannot be before the start date.")


def apply_active_term(db: Session, academic_year: int, term: int) -> None:
    """Write year and term into academic_config and keep auto_combine_sections."""
    row = db.get(AppSetting, "academic_config")
    current = {"academic_year": 2025, "semester": 2, "auto_combine_sections": True}
    if row:
        try:
            loaded = json.loads(row.value_json)
            if isinstance(loaded, dict):
                current = loaded
        except json.JSONDecodeError:
            pass
    current["academic_year"] = academic_year
    current["semester"] = term
    current.setdefault("auto_combine_sections", True)
    serialized = json.dumps(current)
    if row:
        row.value_json = serialized
    else:
        db.add(AppSetting(key="academic_config", value_json=serialized))


def _activate(db: Session, semester: Semester) -> None:
    for other in db.scalars(select(Semester).where(Semester.id != semester.id)).all():
        other.is_active = False
    semester.is_active = True
    apply_active_term(db, semester.academic_year, semester.term)


def _to_out(row: Semester) -> SemesterOut:
    return SemesterOut(
        id=row.id,
        name=row.name,
        academic_year=row.academic_year,
        term=row.term,
        start_date=row.start_date,
        end_date=row.end_date,
        is_active=row.is_active,
    )


@router.get("", response_model=list[SemesterOut])
def list_semesters(
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[SemesterOut]:
    """List named semesters. Courses and schedules are left unchanged."""
    rows = db.scalars(
        select(Semester).order_by(Semester.academic_year.desc(), Semester.term.desc(), Semester.id.desc())
    ).all()
    return [_to_out(row) for row in rows]


@router.post("", response_model=SemesterOut, status_code=status.HTTP_201_CREATED)
def create_semester(
    payload: SemesterCreate,
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> SemesterOut:
    """Create an inactive semester. Dates are optional."""
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Semester name is required.")
    _check_dates(payload.start_date, payload.end_date)
    if db.scalar(select(Semester).where(Semester.name == name)) is not None:
        raise HTTPException(status_code=409, detail="A semester with that name already exists.")

    row = Semester(
        name=name,
        academic_year=payload.academic_year,
        term=payload.term,
        start_date=payload.start_date,
        end_date=payload.end_date,
        is_active=False,
    )
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A semester with that name already exists.") from None
    db.refresh(row)
    return _to_out(row)


@router.patch("/{semester_id}", response_model=SemesterOut)
def update_semester(
    semester_id: int,
    payload: SemesterUpdate,
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> SemesterOut:
    """Edit a semester's name, year, term, or dates. Does not delete courses or schedules."""
    row = db.get(Semester, semester_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Semester not found.")

    data = payload.model_dump(exclude_unset=True)
    if "name" in data:
        name = (data["name"] or "").strip()
        if not name:
            raise HTTPException(status_code=400, detail="Semester name is required.")
        clash = db.scalar(select(Semester).where(Semester.name == name, Semester.id != row.id))
        if clash is not None:
            raise HTTPException(status_code=409, detail="A semester with that name already exists.")
        row.name = name
    if "academic_year" in data and data["academic_year"] is not None:
        row.academic_year = data["academic_year"]
    if "term" in data and data["term"] is not None:
        row.term = data["term"]
    if "start_date" in data:
        row.start_date = data["start_date"]
    if "end_date" in data:
        row.end_date = data["end_date"]
    _check_dates(row.start_date, row.end_date)

    if row.is_active and ("academic_year" in data or "term" in data):
        apply_active_term(db, row.academic_year, row.term)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A semester with that name already exists.") from None
    db.refresh(row)
    return _to_out(row)


@router.post("/{semester_id}/activate", response_model=SemesterOut)
def activate_semester(
    semester_id: int,
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> SemesterOut:
    """Make this the only active semester and publish its year and term to academic_config."""
    row = db.get(Semester, semester_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Semester not found.")
    _check_dates(row.start_date, row.end_date)
    _activate(db, row)
    db.commit()
    db.refresh(row)
    return _to_out(row)
