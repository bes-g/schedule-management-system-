"""OR-Tools CP-SAT timetable optimizer, capacity/combining engine, and infeasibility diagnostics."""

from __future__ import annotations

import json
import time
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

from ortools.sat.python import cp_model
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import (
    AppSetting,
    Course,
    CourseAssignment,
    Room,
    Schedule,
    ScheduledSession,
    ScheduledSessionSection,
    Section,
    Teacher,
    TimeSlot,
)
from app.services.seed_service import (
    DEFAULT_ECTS_MAPPING,
    DEFAULT_LUNCH_WINDOW,
    DEFAULT_WORKING_DAYS,
)


def _hhmm_to_min(val: str) -> int:
    hh, mm = val.split(":")
    return int(hh) * 60 + int(mm)


def _read_setting(db: Session, key: str, fallback: Any) -> Any:
    row = db.get(AppSetting, key)
    if not row:
        return fallback
    try:
        return json.loads(row.value_json)
    except json.JSONDecodeError:
        return fallback


@dataclass
class ClassUnit:
    """A single scheduled teaching unit: one course + 1 or more combined sections + optional teacher."""

    unit_key: str
    course: Course
    sections: list[Section]
    teacher: Teacher | None
    student_count: int
    blocks: list[str]  # e.g. ["long", "short"] or ["extended"]

    @property
    def section_label(self) -> str:
        return " & ".join(s.name for s in self.sections)


@dataclass
class SessionRequirement:
    """One weekly meeting belonging to a ClassUnit."""

    req_idx: int
    unit: ClassUnit
    block_kind: str  # "short" | "long" | "extended"
    allowed_slots: list[TimeSlot]
    allowed_rooms: list[Room]
    allowed_days: list[str]


@dataclass
class LockedPlacement:
    """Pre-pinned placement from an existing schedule when locking slots."""

    course_id: int
    section_ids: tuple[int, ...]
    day: str
    slot_id: int
    room_id: int


@dataclass
class DiagnosticIssue:
    """Clear actionable failure or warning message for the admin."""

    category: str
    message: str
    suggestion: str


@dataclass
class OptimizationOutcome:
    """Result returned by the timetable optimizer."""

    success: bool
    solver_status: str
    solver_time_ms: int
    issues: list[DiagnosticIssue] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    placements: list[dict[str, Any]] = field(default_factory=list)
    summary: dict[str, Any] = field(default_factory=dict)


def _resolve_blocks_for_course(
    course: Course,
    ects_mapping: dict[str, Any],
    allow_global_extended: bool,
) -> list[str]:
    rule = ects_mapping.get(str(course.ects))
    if rule and isinstance(rule.get("blocks"), list) and rule["blocks"]:
        blocks = list(rule["blocks"])
    else:
        if course.ects <= 2:
            blocks = ["short"]
        elif course.ects == 3:
            blocks = ["long"]
        elif course.ects == 4:
            blocks = ["short", "short"]
        elif course.ects == 5:
            blocks = ["long", "short"]
        elif course.ects == 6:
            blocks = ["long", "long"]
        else:
            blocks = ["long", "long", "short"]

    if (course.allow_extended_block or allow_global_extended) and course.allow_extended_block:
        # Collapse normal blocks into an explicit 4-hour extended session (plus remainder if >6 ECTS)
        if course.ects <= 6:
            return ["extended"]
        return ["extended", "short"]
    return blocks


def _pick_compatible_slots(block_kind: str, active_slots: list[TimeSlot]) -> list[TimeSlot]:
    normal_slots = [s for s in active_slots if not s.is_extended_exception]
    ext_slots = [s for s in active_slots if s.is_extended_exception]

    if block_kind == "extended":
        return ext_slots

    if block_kind == "short":
        preferred = [s for s in normal_slots if 90 <= s.duration_minutes <= 125]
        return preferred if preferred else normal_slots

    if block_kind == "long":
        preferred = [s for s in normal_slots if 126 <= s.duration_minutes <= 180]
        return preferred if preferred else normal_slots

    return normal_slots


def _parse_teacher_availability(teacher: Teacher | None, working_days: list[str], active_slots: list[TimeSlot]) -> dict[str, set[str]]:
    if teacher is None:
        all_codes = {s.code for s in active_slots}
        return {d: set(all_codes) for d in working_days}
    try:
        raw = json.loads(teacher.availability_json or "{}")
    except json.JSONDecodeError:
        raw = {}
    if not isinstance(raw, dict) or not raw:
        all_codes = {s.code for s in active_slots}
        return {d: set(all_codes) for d in working_days}
    return {
        d: set(raw.get(d, []))
        for d in working_days
    }


def _build_class_units(
    db: Session,
    semester: int,
    auto_combine: bool,
    ects_mapping: dict[str, Any],
    rooms_by_type: dict[str, list[Room]],
    allow_global_extended: bool,
) -> tuple[list[ClassUnit], list[DiagnosticIssue], list[str]]:
    courses = db.scalars(
        select(Course)
        .where(
            Course.semester == semester,
            Course.is_active.is_(True),
            Course.required_room_type != "none",
        )
        .options(
            selectinload(Course.assignments).selectinload(CourseAssignment.teacher),
        )
        .order_by(Course.year, Course.code)
    ).all()

    sections = db.scalars(
        select(Section)
        .where(Section.is_active.is_(True), Section.student_count > 0)
        .order_by(Section.year, Section.sort_order, Section.name)
    ).all()

    issues: list[DiagnosticIssue] = []
    warnings: list[str] = []
    units: list[ClassUnit] = []

    for course in courses:
        eligible_sections = [
            sec
            for sec in sections
            if sec.year == course.year
            and (course.elective_stream is None or sec.stream == course.elective_stream)
        ]
        if not eligible_sections:
            continue

        assign_by_sec = {a.section_id: a for a in course.assignments}
        blocks = _resolve_blocks_for_course(course, ects_mapping, allow_global_extended)
        candidate_rooms = rooms_by_type.get(course.required_room_type, [])
        max_room_cap = max((r.capacity for r in candidate_rooms), default=0)

        # 1. Explicit combine groups
        explicit_groups: dict[str, list[Section]] = defaultdict(list)
        ungrouped: list[Section] = []
        for sec in eligible_sections:
            a = assign_by_sec.get(sec.id)
            if a and a.combine_group:
                explicit_groups[a.combine_group].append(sec)
            else:
                ungrouped.append(sec)

        for grp_name, grp_secs in explicit_groups.items():
            teacher_ids = {
                assign_by_sec[s.id].teacher_id
                for s in grp_secs
                if s.id in assign_by_sec and assign_by_sec[s.id].teacher_id is not None
            }
            if len(teacher_ids) > 1:
                issues.append(
                    DiagnosticIssue(
                        category="combine_conflict",
                        message=(
                            f"Combined group '{grp_name}' for {course.code} has multiple different teachers assigned."
                        ),
                        suggestion="Assign a single teacher to all sections in the combined group.",
                    )
                )
                continue
            teacher_obj = None
            for s in grp_secs:
                a = assign_by_sec.get(s.id)
                if a and a.teacher and a.teacher.is_active:
                    teacher_obj = a.teacher
                    break
            total_students = sum(s.student_count for s in grp_secs)
            units.append(
                ClassUnit(
                    unit_key=f"c{course.id}_grp_{grp_name}",
                    course=course,
                    sections=grp_secs,
                    teacher=teacher_obj,
                    student_count=total_students,
                    blocks=blocks,
                )
            )

        # 2. Ungrouped sections: auto-combine by teacher when room capacity allows
        if auto_combine and len(ungrouped) > 1 and max_room_cap > 0:
            by_teacher: dict[int | None, list[Section]] = defaultdict(list)
            for sec in ungrouped:
                a = assign_by_sec.get(sec.id)
                tid = a.teacher_id if (a and a.teacher and a.teacher.is_active) else None
                by_teacher[tid].append(sec)

            for tid, secs_for_teacher in by_teacher.items():
                # Pack smaller sections first so largest sections don't block valid merges
                ordered = sorted(secs_for_teacher, key=lambda s: s.student_count)
                teacher_obj = None
                if tid is not None:
                    for s in ordered:
                        a = assign_by_sec.get(s.id)
                        if a and a.teacher:
                            teacher_obj = a.teacher
                            break

                current_batch: list[Section] = []
                current_size = 0
                batch_idx = 0
                for sec in ordered:
                    if sec.student_count > max_room_cap:
                        # Flush existing batch, keep oversized section alone so pre-check catches exact culprit
                        if current_batch:
                            batch_idx += 1
                            units.append(
                                ClassUnit(
                                    unit_key=f"c{course.id}_auto_{tid}_{batch_idx}",
                                    course=course,
                                    sections=current_batch,
                                    teacher=teacher_obj,
                                    student_count=current_size,
                                    blocks=blocks,
                                )
                            )
                            current_batch = []
                            current_size = 0
                        batch_idx += 1
                        units.append(
                            ClassUnit(
                                unit_key=f"c{course.id}_sec_{sec.id}",
                                course=course,
                                sections=[sec],
                                teacher=teacher_obj,
                                student_count=sec.student_count,
                                blocks=blocks,
                            )
                        )
                        continue

                    if current_batch and current_size + sec.student_count <= max_room_cap:
                        current_batch.append(sec)
                        current_size += sec.student_count
                    else:
                        if current_batch:
                            batch_idx += 1
                            units.append(
                                ClassUnit(
                                    unit_key=f"c{course.id}_auto_{tid}_{batch_idx}",
                                    course=course,
                                    sections=current_batch,
                                    teacher=teacher_obj,
                                    student_count=current_size,
                                    blocks=blocks,
                                )
                            )
                        current_batch = [sec]
                        current_size = sec.student_count

                if current_batch:
                    batch_idx += 1
                    units.append(
                        ClassUnit(
                            unit_key=f"c{course.id}_auto_{tid}_{batch_idx}",
                            course=course,
                            sections=current_batch,
                            teacher=teacher_obj,
                            student_count=current_size,
                            blocks=blocks,
                        )
                    )
        else:
            for sec in ungrouped:
                a = assign_by_sec.get(sec.id)
                teacher_obj = a.teacher if (a and a.teacher and a.teacher.is_active) else None
                units.append(
                    ClassUnit(
                        unit_key=f"c{course.id}_sec_{sec.id}",
                        course=course,
                        sections=[sec],
                        teacher=teacher_obj,
                        student_count=sec.student_count,
                        blocks=blocks,
                    )
                )

    return units, issues, warnings


def optimize_timetable(
    db: Session,
    semester: int,
    academic_year: int | None = None,
    auto_combine_override: bool | None = None,
    allow_global_extended: bool = False,
    locked_placements: list[LockedPlacement] | None = None,
    time_limit_seconds: float = 5.0,
) -> OptimizationOutcome:
    """Build and solve the exact CP-SAT timetabling model or return detailed infeasibility diagnostics."""
    t0 = time.perf_counter()

    working_days: list[str] = _read_setting(db, "working_days", DEFAULT_WORKING_DAYS)
    ects_mapping: dict[str, Any] = _read_setting(db, "ects_mapping", DEFAULT_ECTS_MAPPING)
    academic_cfg: dict[str, Any] = _read_setting(
        db, "academic_config", {"academic_year": 2025, "semester": semester, "auto_combine_sections": True}
    )
    lunch_window: dict[str, str] = _read_setting(db, "lunch_window", DEFAULT_LUNCH_WINDOW)
    eff_year = academic_year or int(academic_cfg.get("academic_year", 2025))
    auto_combine = (
        auto_combine_override
        if auto_combine_override is not None
        else bool(academic_cfg.get("auto_combine_sections", True))
    )

    active_slots = db.scalars(
        select(TimeSlot).where(TimeSlot.is_active.is_(True)).order_by(TimeSlot.sort_order, TimeSlot.start_time)
    ).all()
    active_rooms = db.scalars(
        select(Room).where(Room.is_active.is_(True)).order_by(Room.capacity, Room.name)
    ).all()

    issues: list[DiagnosticIssue] = []
    if not working_days:
        issues.append(
            DiagnosticIssue("settings", "No active working days configured.", "Enable at least one day in Settings.")
        )
    if not active_slots:
        issues.append(
            DiagnosticIssue("settings", "No active time slots configured.", "Enable morning/afternoon slots in Settings.")
        )
    if not active_rooms:
        issues.append(
            DiagnosticIssue("rooms", "No active rooms available.", "Add or activate at least one room in Rooms.")
        )
    if issues:
        return OptimizationOutcome(
            success=False,
            solver_status="PRECHECK_FAILED",
            solver_time_ms=int((time.perf_counter() - t0) * 1000),
            issues=issues,
        )

    rooms_by_type: dict[str, list[Room]] = defaultdict(list)
    for r in active_rooms:
        rooms_by_type[r.room_type].append(r)

    units, unit_issues, warnings = _build_class_units(
        db=db,
        semester=semester,
        auto_combine=auto_combine,
        ects_mapping=ects_mapping,
        rooms_by_type=rooms_by_type,
        allow_global_extended=allow_global_extended,
    )
    issues.extend(unit_issues)

    if not units and not issues:
        issues.append(
            DiagnosticIssue(
                "curriculum",
                f"No schedulable courses and active student sections found for Semester {semester}.",
                "Ensure courses for this semester are active (room type != 'none') and sections have > 0 students.",
            )
        )

    # Expand ClassUnits into SessionRequirements and run pre-solve capacity/supply checks
    requirements: list[SessionRequirement] = []
    demand_minutes_by_type: dict[str, int] = defaultdict(int)
    section_sessions_count: dict[int, int] = defaultdict(int)
    teacher_minutes_needed: dict[int, int] = defaultdict(int)
    teacher_objs: dict[int, Teacher] = {}

    for unit in units:
        avail_map = _parse_teacher_availability(unit.teacher, working_days, active_slots)
        for block_kind in unit.blocks:
            candidate_slots = _pick_compatible_slots(block_kind, active_slots)
            if not candidate_slots:
                issues.append(
                    DiagnosticIssue(
                        "slots",
                        (
                            f"Course {unit.course.code} requires an extended 4-hour block, "
                            "but no active extended 4-hour time slot is enabled."
                        ),
                        "Activate Whole Morning / Whole Afternoon slots in Settings or disable extended block on the course.",
                    )
                )
                continue

            # Filter slots by teacher availability across working days
            valid_days = [
                d
                for d in working_days
                if any(s.code in avail_map.get(d, set()) for s in candidate_slots)
            ]
            if not valid_days and unit.teacher is not None:
                issues.append(
                    DiagnosticIssue(
                        "teacher_availability",
                        (
                            f"Teacher '{unit.teacher.name}' has no available day/time slot matching "
                            f"{unit.course.code} ({block_kind} block)."
                        ),
                        f"Enable compatible days/slots for {unit.teacher.name} in Teachers.",
                    )
                )
                continue

            type_rooms = rooms_by_type.get(unit.course.required_room_type, [])
            if not type_rooms:
                issues.append(
                    DiagnosticIssue(
                        "room_type",
                        (
                            f"Course {unit.course.code} ({unit.course.title}) requires room type "
                            f"'{unit.course.required_room_type}', which has 0 active rooms."
                        ),
                        f"Add or activate a '{unit.course.required_room_type}' room in Rooms.",
                    )
                )
                continue

            fitting_rooms = [r for r in type_rooms if r.capacity >= unit.student_count]
            if not fitting_rooms:
                max_cap = max(r.capacity for r in type_rooms)
                issues.append(
                    DiagnosticIssue(
                        "room_capacity",
                        (
                            f"{unit.course.code} for Year {unit.course.year} ({unit.section_label}, "
                            f"{unit.student_count} students) exceeds largest active '{unit.course.required_room_type}' "
                            f"room capacity ({max_cap})."
                        ),
                        "Increase room capacity, reduce section student count, or split combined sections.",
                    )
                )
                continue

            min_dur = min(s.duration_minutes for s in candidate_slots)
            demand_minutes_by_type[unit.course.required_room_type] += min_dur
            for sec in unit.sections:
                section_sessions_count[sec.id] += 1
            if unit.teacher is not None:
                teacher_objs[unit.teacher.id] = unit.teacher
                teacher_minutes_needed[unit.teacher.id] += min_dur

            requirements.append(
                SessionRequirement(
                    req_idx=len(requirements),
                    unit=unit,
                    block_kind=block_kind,
                    allowed_slots=candidate_slots,
                    allowed_rooms=fitting_rooms,
                    allowed_days=valid_days,
                )
            )

    # Room-type weekly hours supply check
    normal_day_minutes = sum(s.duration_minutes for s in active_slots if not s.is_extended_exception)
    max_day_minutes = max(normal_day_minutes, max((s.duration_minutes for s in active_slots), default=0))
    for rtype, req_mins in demand_minutes_by_type.items():
        type_rooms = rooms_by_type.get(rtype, [])
        avail_mins = len(type_rooms) * len(working_days) * max_day_minutes
        if req_mins > avail_mins:
            issues.append(
                DiagnosticIssue(
                    "room_supply",
                    (
                        f"Not enough '{rtype}' room hours: {req_mins / 60:.1f} hrs/week required, "
                        f"but {len(type_rooms)} active room(s) only provide {avail_mins / 60:.1f} hrs/week."
                    ),
                    f"Add another '{rtype}' room or enable an additional working day (e.g., Saturday).",
                )
            )

    # Teacher weekly capacity check (considering available days and max_hours_per_day)
    for tid, req_mins in teacher_minutes_needed.items():
        teacher = teacher_objs[tid]
        avail_map = _parse_teacher_availability(teacher, working_days, active_slots)
        daily_cap = int(round(teacher.max_hours_per_day * 60))
        teacher_weekly_cap = 0
        for d in working_days:
            day_slots = [s for s in active_slots if s.code in avail_map.get(d, set())]
            if day_slots:
                # Upper bound of teachable minutes on day d (non-overlapping half-days capped by daily_cap)
                day_max = sum(s.duration_minutes for s in day_slots if not s.is_extended_exception)
                ext_max = sum(s.duration_minutes for s in day_slots if s.is_extended_exception)
                teacher_weekly_cap += min(daily_cap, max(day_max, ext_max))
        if req_mins > teacher_weekly_cap:
            issues.append(
                DiagnosticIssue(
                    "teacher_capacity",
                    (
                        f"Teacher '{teacher.name}' requires at least {req_mins / 60:.1f} hrs/week, "
                        f"exceeding their available capacity ({teacher_weekly_cap / 60:.1f} hrs/week "
                        f"with max {teacher.max_hours_per_day} hrs/day)."
                    ),
                    f"Increase {teacher.name}'s available days/slots, raise max hours/day, or reassign a section.",
                )
            )

    # Section weekly slot count check
    normal_slots_per_day = len([s for s in active_slots if not s.is_extended_exception])
    max_sec_slots = len(working_days) * max(normal_slots_per_day, 1)
    sections_by_id = {
        s.id: s
        for s in db.scalars(select(Section)).all()
    }
    for sec_id, cnt in section_sessions_count.items():
        if cnt > max_sec_slots:
            sec = sections_by_id.get(sec_id)
            sec_desc = f"Year {sec.year} Section {sec.name}" if sec else f"Section {sec_id}"
            issues.append(
                DiagnosticIssue(
                    "section_load",
                    f"{sec_desc} has {cnt} required weekly sessions, exceeding {max_sec_slots} available slots.",
                    "Enable another working day or reduce course load / ECTS blocks.",
                )
            )

    if issues:
        # Deduplicate identical messages
        seen_msgs = set()
        unique_issues = []
        for iss in issues:
            if iss.message not in seen_msgs:
                seen_msgs.add(iss.message)
                unique_issues.append(iss)
        return OptimizationOutcome(
            success=False,
            solver_status="PRECHECK_FAILED",
            solver_time_ms=int((time.perf_counter() - t0) * 1000),
            issues=unique_issues,
            warnings=warnings,
        )

    # Build CP-SAT model
    slot_intervals = {
        s.id: (_hhmm_to_min(s.start_time), _hhmm_to_min(s.end_time))
        for s in active_slots
    }
    # Distinct boundary points for interval overlap checks
    time_points = sorted({start for start, _ in slot_intervals.values()})
    overlapping_slots_at_point: dict[int, set[int]] = {}
    for pt in time_points:
        overlapping_slots_at_point[pt] = {
            sid for sid, (st, en) in slot_intervals.items() if st <= pt < en
        }

    locked_map: dict[tuple[int, tuple[int, ...]], list[LockedPlacement]] = defaultdict(list)
    if locked_placements:
        for lp in locked_placements:
            locked_map[(lp.course_id, tuple(sorted(lp.section_ids)))].append(lp)

    outcome = _solve_cpsat(
        requirements=requirements,
        working_days=working_days,
        active_slots=active_slots,
        overlapping_slots_at_point=overlapping_slots_at_point,
        locked_map=locked_map,
        time_limit_seconds=time_limit_seconds,
        relax_mode=False,
    )

    if not outcome.success:
        # Run diagnostic relaxation pass to explain exact conflict
        diag = _diagnose_infeasibility(
            requirements=requirements,
            working_days=working_days,
            active_slots=active_slots,
            overlapping_slots_at_point=overlapping_slots_at_point,
            locked_map=locked_map,
        )
        outcome.issues.extend(diag)

    outcome.warnings.extend(warnings)
    outcome.solver_time_ms = int((time.perf_counter() - t0) * 1000)
    outcome.summary = {
        "academic_year": eff_year,
        "semester": semester,
        "total_units": len(units),
        "total_sessions": len(requirements),
        "combined_units": sum(1 for u in units if len(u.sections) > 1),
        "working_days": working_days,
        "lunch_window": lunch_window,
    }
    return outcome


def _solve_cpsat(
    requirements: list[SessionRequirement],
    working_days: list[str],
    active_slots: list[TimeSlot],
    overlapping_slots_at_point: dict[int, set[int]],
    locked_map: dict[tuple[int, tuple[int, ...]], list[LockedPlacement]],
    time_limit_seconds: float,
    relax_mode: bool = False,
) -> OptimizationOutcome:
    model = cp_model.CpModel()
    slot_by_id = {s.id: s for s in active_slots}
    room_by_id = {}
    for req in requirements:
        for r in req.allowed_rooms:
            room_by_id[r.id] = r

    # vars[(req_idx, day, slot_id, room_id)] -> BoolVar
    choice_vars: dict[tuple[int, str, int, int], cp_model.IntVar] = {}
    req_vars: dict[int, list[tuple[str, int, int, cp_model.IntVar]]] = defaultdict(list)

    room_point_vars: dict[tuple[int, str, int], list[cp_model.IntVar]] = defaultdict(list)
    section_point_vars: dict[tuple[int, str, int], list[cp_model.IntVar]] = defaultdict(list)
    teacher_point_vars: dict[tuple[int, str, int], list[cp_model.IntVar]] = defaultdict(list)
    teacher_day_terms: dict[tuple[int, str], list[tuple[int, cp_model.IntVar]]] = defaultdict(list)
    unit_day_vars: dict[tuple[str, str], list[cp_model.IntVar]] = defaultdict(list)

    # Consume locked placements per unit key greedily
    locked_consumed: dict[tuple[int, tuple[int, ...]], int] = defaultdict(int)
    unplaced_vars: list[tuple[SessionRequirement, cp_model.IntVar]] = []

    objective_terms: list[cp_model.LinearExpr] = []

    for req in requirements:
        avail_map = _parse_teacher_availability(req.unit.teacher, working_days, active_slots)
        lock_key = (req.unit.course.id, tuple(sorted(s.id for s in req.unit.sections)))
        locks_for_unit = locked_map.get(lock_key, [])
        used_idx = locked_consumed[lock_key]
        pinned: LockedPlacement | None = None
        if used_idx < len(locks_for_unit):
            pinned = locks_for_unit[used_idx]
            locked_consumed[lock_key] += 1

        for day in req.allowed_days:
            if pinned and day != pinned.day:
                continue
            allowed_codes_today = avail_map.get(day, set())
            for slot in req.allowed_slots:
                if pinned and slot.id != pinned.slot_id:
                    continue
                if req.unit.teacher is not None and slot.code not in allowed_codes_today and not pinned:
                    continue
                for room in req.allowed_rooms:
                    if pinned and room.id != pinned.room_id:
                        continue
                    v = model.new_bool_var(f"x_r{req.req_idx}_{day}_s{slot.id}_rm{room.id}")
                    choice_vars[(req.req_idx, day, slot.id, room.id)] = v
                    req_vars[req.req_idx].append((day, slot.id, room.id, v))

                    # Index by conflict time points
                    for pt, overlap_set in overlapping_slots_at_point.items():
                        if slot.id in overlap_set:
                            room_point_vars[(room.id, day, pt)].append(v)
                            for sec in req.unit.sections:
                                section_point_vars[(sec.id, day, pt)].append(v)
                            if req.unit.teacher is not None:
                                teacher_point_vars[(req.unit.teacher.id, day, pt)].append(v)

                    if req.unit.teacher is not None:
                        teacher_day_terms[(req.unit.teacher.id, day)].append((slot.duration_minutes, v))

                    unit_day_vars[(req.unit.unit_key, day)].append(v)

                    # Soft preference: tight room fit (avoid wasting huge 80-seat rooms on small 15-student streams)
                    waste = max(0, room.capacity - req.unit.student_count)
                    # Slight preference for morning & earlier days
                    day_idx = working_days.index(day)
                    slot_penalty = slot.sort_order * 2
                    objective_terms.append((waste + day_idx + slot_penalty) * v)

        vars_for_req = [v for _, _, _, v in req_vars[req.req_idx]]
        if not vars_for_req:
            return OptimizationOutcome(
                success=False,
                solver_status="NO_DOMAIN",
                solver_time_ms=0,
                issues=[
                    DiagnosticIssue(
                        "domain",
                        f"No valid (day, slot, room) option exists for {req.unit.course.code} ({req.unit.section_label}).",
                        "Check locked slots, teacher availability, and room type/capacity.",
                    )
                ],
            )
        if relax_mode:
            unplaced = model.new_bool_var(f"unplaced_{req.req_idx}")
            model.add(sum(vars_for_req) + unplaced == 1)
            unplaced_vars.append((req, unplaced))
            objective_terms.append(100000 * unplaced)
        else:
            model.add_exactly_one(vars_for_req)

    # Hard constraints: no room, section, or teacher overlap at any time point
    for vs in room_point_vars.values():
        if len(vs) > 1:
            model.add_at_most_one(vs)
    for vs in section_point_vars.values():
        if len(vs) > 1:
            model.add_at_most_one(vs)
    for vs in teacher_point_vars.values():
        if len(vs) > 1:
            model.add_at_most_one(vs)

    # Teacher max daily hours
    teacher_cap_lookup: dict[int, int] = {}
    for req in requirements:
        if req.unit.teacher is not None:
            teacher_cap_lookup[req.unit.teacher.id] = int(round(req.unit.teacher.max_hours_per_day * 60))
    for (tid, _day), terms in teacher_day_terms.items():
        cap_mins = teacher_cap_lookup[tid]
        model.add(sum(dur * v for dur, v in terms) <= cap_mins)

    # Spread multi-session courses across distinct days when possible
    unit_block_counts = {req.unit.unit_key: len(req.unit.blocks) for req in requirements}
    for (ukey, _day), vs in unit_day_vars.items():
        if len(vs) > 1 and unit_block_counts.get(ukey, 1) <= len(working_days):
            model.add_at_most_one(vs)

    if objective_terms:
        model.minimize(sum(objective_terms))

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit_seconds
    solver.parameters.num_search_workers = 4
    status = solver.solve(model)
    status_name = solver.status_name(status)

    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return OptimizationOutcome(success=False, solver_status=status_name, solver_time_ms=0)

    if relax_mode:
        unplaced_reqs = [req for req, var in unplaced_vars if solver.value(var) == 1]
        if unplaced_reqs:
            diag = []
            for req in unplaced_reqs[:6]:
                teacher_msg = f" (teacher: {req.unit.teacher.name})" if req.unit.teacher else ""
                diag.append(
                    DiagnosticIssue(
                        "scheduling_conflict",
                        (
                            f"Could not place {req.unit.course.code} for Year {req.unit.course.year} "
                            f"({req.unit.section_label}, room type '{req.unit.course.required_room_type}'{teacher_msg}) "
                            "without causing a room, section, or teacher clash."
                        ),
                        "Add capacity/rooms for that room type, relax teacher availability/max hours, or uncombine/adjust sections.",
                    )
                )
            return OptimizationOutcome(
                success=False,
                solver_status="INFEASIBLE",
                solver_time_ms=0,
                issues=diag,
            )

    placements = []
    for req in requirements:
        for day, slot_id, room_id, v in req_vars[req.req_idx]:
            if solver.value(v) == 1:
                slot = slot_by_id[slot_id]
                room = room_by_id[room_id]
                lock_key = (req.unit.course.id, tuple(sorted(s.id for s in req.unit.sections)))
                is_locked = any(
                    lp.day == day and lp.slot_id == slot.id and lp.room_id == room.id
                    for lp in locked_map.get(lock_key, [])
                )
                placements.append(
                    {
                        "course": req.unit.course,
                        "teacher": req.unit.teacher,
                        "room": room,
                        "slot": slot,
                        "day": day,
                        "sections": req.unit.sections,
                        "section_label": req.unit.section_label,
                        "student_count": req.unit.student_count,
                        "is_locked": is_locked,
                    }
                )
                break

    return OptimizationOutcome(
        success=True,
        solver_status=status_name,
        solver_time_ms=0,
        placements=placements,
    )


def _diagnose_infeasibility(
    requirements: list[SessionRequirement],
    working_days: list[str],
    active_slots: list[TimeSlot],
    overlapping_slots_at_point: dict[int, set[int]],
    locked_map: dict[tuple[int, tuple[int, ...]], list[LockedPlacement]],
) -> list[DiagnosticIssue]:
    """Run a relaxed CP-SAT pass to surface the exact conflicting course/teacher/room bottleneck."""
    relaxed = _solve_cpsat(
        requirements=requirements,
        working_days=working_days,
        active_slots=active_slots,
        overlapping_slots_at_point=overlapping_slots_at_point,
        locked_map=locked_map,
        time_limit_seconds=6.0,
        relax_mode=True,
    )
    if relaxed.issues:
        return relaxed.issues
    return [
        DiagnosticIssue(
            "infeasible",
            "No clash-free timetable satisfies all active room, section, slot, and teacher constraints simultaneously.",
            "Try increasing room availability, relaxing teacher availability/daily limits, or adding a working day.",
        )
    ]


def persist_generated_schedule(
    db: Session,
    name: str,
    academic_year: int,
    semester: int,
    outcome: OptimizationOutcome,
    publish: bool = False,
) -> Schedule:
    """Save an OptimizationOutcome as a persistent Schedule with snapshot session records."""
    if publish:
        db.query(Schedule).filter(Schedule.status == "published").update({Schedule.status: "draft"})

    sched = Schedule(
        name=name,
        academic_year=academic_year,
        semester=semester,
        status="published" if publish else "draft",
        is_stale=False,
        stale_reason=None,
        solver_status=outcome.solver_status,
        solver_time_ms=outcome.solver_time_ms,
        diagnostics_json=json.dumps({"warnings": outcome.warnings, "summary": outcome.summary}),
        config_snapshot_json=json.dumps(outcome.summary),
    )
    db.add(sched)
    db.flush()

    for p in outcome.placements:
        course: Course = p["course"]
        teacher: Teacher | None = p["teacher"]
        room: Room = p["room"]
        slot: TimeSlot = p["slot"]
        sections: list[Section] = p["sections"]

        sess = ScheduledSession(
            schedule_id=sched.id,
            course_id=course.id,
            teacher_id=teacher.id if teacher else None,
            room_id=room.id,
            time_slot_id=slot.id,
            day=p["day"],
            is_locked=bool(p["is_locked"]),
            course_code=course.code,
            course_title=course.title,
            course_color=course.color,
            room_name=room.name,
            room_type=room.room_type,
            teacher_name=teacher.name if teacher else "TBA",
            slot_code=slot.code,
            slot_label=slot.label,
            start_time=slot.start_time,
            end_time=slot.end_time,
            year=course.year,
            section_label=p["section_label"],
            student_count=p["student_count"],
        )
        db.add(sess)
        db.flush()

        for sec in sections:
            db.add(
                ScheduledSessionSection(
                    session_id=sess.id,
                    section_id=sec.id,
                    section_name=sec.name,
                    year=sec.year,
                )
            )

    db.commit()
    db.refresh(sched)
    return sched
