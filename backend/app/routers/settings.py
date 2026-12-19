"""System settings: working days, lunch break, configurable time slots, and ECTS-to-hours rules."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AdminAccount, AppSetting, TimeSlot
from app.schemas import (
    EctsRuleSchema,
    GeneralSettingsUpdate,
    SettingsResponse,
    TimeSlotCreate,
    TimeSlotSummary,
    TimeSlotUpdate,
)
from app.security import require_admin
from app.services.audit_service import record_audit
from app.services.schedule_state import mark_schedules_stale
from app.services.seed_service import (
    DEFAULT_ECTS_MAPPING,
    DEFAULT_LUNCH_WINDOW,
    DEFAULT_WORKING_DAYS,
    PRESET_TIME_SLOTS,
)

router = APIRouter(prefix="/api/settings", tags=["settings"])

VALID_DAYS = {"mon", "tue", "wed", "thu", "fri", "sat", "sun"}


def _parse_hhmm(val: str) -> int:
    hh, mm = val.split(":")
    h, m = int(hh), int(mm)
    if not (0 <= h <= 23 and 0 <= m <= 59):
        raise ValueError("Time out of range")
    return h * 60 + m


def _validate_slot_duration(start_time: str, end_time: str, is_extended: bool) -> int:
    """Enforce normal class slots in [90, 180] min, allowing 240 min ONLY when explicit exception is enabled."""
    try:
        start_min = _parse_hhmm(start_time)
        end_min = _parse_hhmm(end_time)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid time format: {exc}") from exc

    dur = end_min - start_min
    if dur <= 0:
        raise HTTPException(status_code=400, detail="End time must be after start time.")
    if is_extended:
        if dur < 90 or dur > 240:
            raise HTTPException(
                status_code=400,
                detail="Extended block exception must be between 1.5 hours (90 min) and 4 hours (240 min).",
            )
    else:
        if dur < 90 or dur > 180:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Normal class slot duration ({dur} min) must be between 1.5 hours (90 min) "
                    "and 3 hours (180 min). Enable the explicit 4-hour extended block exception for longer sessions."
                ),
            )
    return dur


def _read_json_setting(db: Session, key: str, fallback):
    row = db.get(AppSetting, key)
    if not row:
        return fallback
    try:
        return json.loads(row.value_json)
    except json.JSONDecodeError:
        return fallback


def _write_json_setting(db: Session, key: str, value) -> None:
    row = db.get(AppSetting, key)
    serialized = json.dumps(value)
    if row:
        row.value_json = serialized
    else:
        db.add(AppSetting(key=key, value_json=serialized))


def _slot_to_summary(s: TimeSlot) -> TimeSlotSummary:
    return TimeSlotSummary(
        id=s.id,
        code=s.code,
        label=s.label,
        half_day=s.half_day,
        start_time=s.start_time,
        end_time=s.end_time,
        duration_minutes=s.duration_minutes,
        is_extended_exception=s.is_extended_exception,
        is_active=s.is_active,
        sort_order=s.sort_order,
    )


@router.get("", response_model=SettingsResponse)
def get_settings(
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> SettingsResponse:
    """Return full scheduling settings, time slots, and ECTS-to-hours rules."""
    working_days = _read_json_setting(db, "working_days", DEFAULT_WORKING_DAYS)
    lunch_window = _read_json_setting(db, "lunch_window", DEFAULT_LUNCH_WINDOW)
    ects_raw = _read_json_setting(db, "ects_mapping", DEFAULT_ECTS_MAPPING)
    academic = _read_json_setting(
        db, "academic_config", {"academic_year": 2025, "semester": 2, "auto_combine_sections": True}
    )
    setup = _read_json_setting(db, "setup_status", {"completed": False})
    slots = db.scalars(select(TimeSlot).order_by(TimeSlot.sort_order, TimeSlot.start_time)).all()

    return SettingsResponse(
        working_days=working_days,
        lunch_window=lunch_window,
        ects_mapping={k: EctsRuleSchema(**v) for k, v in ects_raw.items()},
        academic_year=int(academic.get("academic_year", 2025)),
        semester=int(academic.get("semester", 2)),
        auto_combine_sections=bool(academic.get("auto_combine_sections", True)),
        setup_completed=bool(setup.get("completed", False)),
        time_slots=[_slot_to_summary(s) for s in slots],
    )


@router.put("/general", response_model=SettingsResponse)
def update_general_settings(
    payload: GeneralSettingsUpdate,
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> SettingsResponse:
    """Update working days, lunch window, active term, and auto-combine option."""
    days = [d.strip().lower() for d in payload.working_days if d.strip().lower() in VALID_DAYS]
    if not days:
        raise HTTPException(status_code=400, detail="Select at least one valid working day.")
    # Deduplicate preserving canonical day order
    order = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
    ordered_days = [d for d in order if d in set(days)]

    _write_json_setting(db, "working_days", ordered_days)
    _write_json_setting(db, "lunch_window", payload.lunch_window)
    _write_json_setting(
        db,
        "academic_config",
        {
            "academic_year": payload.academic_year,
            "semester": payload.semester,
            "auto_combine_sections": payload.auto_combine_sections,
        },
    )
    if payload.setup_completed is not None:
        setup = _read_json_setting(db, "setup_status", {"completed": False, "current_step": 1})
        setup["completed"] = payload.setup_completed
        _write_json_setting(db, "setup_status", setup)

    record_audit(db, _admin.username, "update", "settings", "general", "Updated general scheduling settings.")
    mark_schedules_stale(db, "Working days or academic term settings changed.")
    db.commit()
    return get_settings(_admin=_admin, db=db)


@router.put("/ects", response_model=SettingsResponse)
def update_ects_mapping(
    mapping: dict[str, EctsRuleSchema],
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> SettingsResponse:
    """Update configurable ECTS-to-weekly-hours and slot block breakdown rules."""
    valid_block_types = {"short", "long", "extended"}
    cleaned = {}
    for ects_key, rule in mapping.items():
        if not ects_key.isdigit() or int(ects_key) <= 0:
            raise HTTPException(status_code=400, detail=f"Invalid ECTS key '{ects_key}'.")
        for b in rule.blocks:
            if b not in valid_block_types:
                raise HTTPException(
                    status_code=400,
                    detail=f"Block type '{b}' must be one of: short, long, extended.",
                )
        cleaned[str(int(ects_key))] = {
            "weekly_hours": round(float(rule.weekly_hours), 2),
            "blocks": list(rule.blocks),
        }

    _write_json_setting(db, "ects_mapping", cleaned)
    record_audit(db, _admin.username, "update", "settings", "ects", "Updated ECTS mapping.")
    mark_schedules_stale(db, "ECTS-to-hours mapping updated.")
    db.commit()
    return get_settings(_admin=_admin, db=db)


@router.post("/slots", response_model=TimeSlotSummary, status_code=status.HTTP_201_CREATED)
def create_time_slot(
    payload: TimeSlotCreate,
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> TimeSlotSummary:
    """Create a configurable class time slot enforcing the 1.5h-3h / 4h-exception duration rules."""
    code = payload.code.strip().upper()
    if db.scalar(select(TimeSlot).where(TimeSlot.code == code)):
        raise HTTPException(status_code=409, detail=f"Time slot '{code}' already exists.")
    dur = _validate_slot_duration(payload.start_time, payload.end_time, payload.is_extended_exception)
    slot = TimeSlot(
        code=code,
        label=payload.label.strip(),
        half_day=payload.half_day,
        start_time=payload.start_time,
        end_time=payload.end_time,
        duration_minutes=dur,
        is_extended_exception=payload.is_extended_exception,
        is_active=payload.is_active,
        sort_order=payload.sort_order,
    )
    db.add(slot)
    record_audit(db, _admin.username, "create", "time_slot", slot.id, f"Created time slot '{code}'.")
    mark_schedules_stale(db, f"Time slot '{code}' added.")
    db.commit()
    db.refresh(slot)
    return _slot_to_summary(slot)


@router.patch("/slots/{slot_id}", response_model=TimeSlotSummary)
def update_time_slot(
    slot_id: int,
    payload: TimeSlotUpdate,
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> TimeSlotSummary:
    """Update an existing time slot while enforcing duration constraints."""
    slot = db.get(TimeSlot, slot_id)
    if not slot:
        raise HTTPException(status_code=404, detail="Time slot not found.")

    start_time = payload.start_time if payload.start_time is not None else slot.start_time
    end_time = payload.end_time if payload.end_time is not None else slot.end_time
    is_ext = (
        payload.is_extended_exception
        if payload.is_extended_exception is not None
        else slot.is_extended_exception
    )
    dur = _validate_slot_duration(start_time, end_time, is_ext)

    if payload.label is not None:
        slot.label = payload.label.strip()
    if payload.half_day is not None:
        slot.half_day = payload.half_day
    slot.start_time = start_time
    slot.end_time = end_time
    slot.duration_minutes = dur
    slot.is_extended_exception = is_ext
    if payload.is_active is not None:
        slot.is_active = payload.is_active
    if payload.sort_order is not None:
        slot.sort_order = payload.sort_order

    mark_schedules_stale(db, f"Time slot '{slot.code}' modified.")
    record_audit(db, _admin.username, "update", "time_slot", slot.id, f"Updated time slot '{slot.code}'.")
    db.commit()
    db.refresh(slot)
    return _slot_to_summary(slot)


@router.delete("/slots/{slot_id}")
def delete_time_slot(
    slot_id: int,
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Delete a time slot."""
    slot = db.get(TimeSlot, slot_id)
    if not slot:
        raise HTTPException(status_code=404, detail="Time slot not found.")
    code = slot.code
    db.delete(slot)
    record_audit(db, _admin.username, "delete", "time_slot", slot_id, f"Deleted time slot '{code}'.")
    mark_schedules_stale(db, f"Time slot '{code}' removed.")
    db.commit()
    return {"message": f"Deleted time slot '{code}'."}


@router.post("/slots/reset", response_model=SettingsResponse)
def reset_time_slots(
    _admin: AdminAccount = Depends(require_admin),
    db: Session = Depends(get_db),
) -> SettingsResponse:
    """Restore default Morning/Afternoon slots and ECTS mapping."""
    db.query(TimeSlot).delete()
    db.flush()
    for code, label, half, start, end, dur, is_ext, active, order in PRESET_TIME_SLOTS:
        db.add(
            TimeSlot(
                code=code,
                label=label,
                half_day=half,
                start_time=start,
                end_time=end,
                duration_minutes=dur,
                is_extended_exception=is_ext,
                is_active=active,
                sort_order=order,
            )
        )
    _write_json_setting(db, "ects_mapping", DEFAULT_ECTS_MAPPING)
    _write_json_setting(db, "working_days", DEFAULT_WORKING_DAYS)
    _write_json_setting(db, "lunch_window", DEFAULT_LUNCH_WINDOW)
    record_audit(db, _admin.username, "reset", "settings", "time_slots", "Reset time slots to defaults.")
    mark_schedules_stale(db, "Time slots and ECTS mapping reset to defaults.")
    db.commit()
    return get_settings(_admin=_admin, db=db)
