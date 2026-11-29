"""Excel parsing, normalization, validation, and export utilities using openpyxl."""

from __future__ import annotations

import hashlib
import io
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import openpyxl
from openpyxl.styles import Font, PatternFill

COURSE_PALETTE = [
    "#4f46e5",  # Indigo
    "#0284c7",  # Sky
    "#0d9488",  # Teal
    "#059669",  # Emerald
    "#d97706",  # Amber
    "#e11d48",  # Rose
    "#7c3aed",  # Violet
    "#0891b2",  # Cyan
    "#2563eb",  # Blue
    "#ea580c",  # Orange
    "#c026d3",  # Fuchsia
    "#65a30d",  # Lime
    "#475569",  # Slate
    "#db2777",  # Pink
]

CANONICAL_HEADERS = {
    "year": "year",
    "semester": "semester",
    "elective": "elective",
    "code": "code",
    "title": "title",
    "ects": "ects",
    "label": "label",
    "teacher": "teacher",
}


def pick_course_color(code: str) -> str:
    """Return a deterministic high-contrast hex color for a course code."""
    digest = hashlib.sha256(code.encode("utf-8")).digest()
    return COURSE_PALETTE[digest[0] % len(COURSE_PALETTE)]


def normalize_text(value: Any) -> tuple[str, bool]:
    """Strip hidden/NBSP spaces and collapse repeated spaces. Returns (clean, was_dirty)."""
    if value is None:
        return "", False
    raw = str(value)
    replaced = raw.replace("\xa0", " ").replace("\u200b", "").replace("\ufeff", "")
    cleaned = re.sub(r"\s+", " ", replaced).strip()
    return cleaned, cleaned != raw


@dataclass
class ParsedCourseRow:
    """Normalized course row extracted from an Excel spreadsheet."""

    row_number: int
    year: int
    semester: int
    elective_stream: str | None
    code: str
    title: str
    ects: int
    required_room_type: str
    teacher_name: str | None
    color: str


@dataclass
class ImportIssue:
    """Validation error or warning for an uploaded Excel row."""

    row_number: int
    severity: str  # "error" | "warning"
    field: str
    message: str


@dataclass
class ExcelParseResult:
    """Structured preview result from parsing a curriculum Excel workbook."""

    rows: list[ParsedCourseRow] = field(default_factory=list)
    issues: list[ImportIssue] = field(default_factory=list)
    total_non_empty_rows: int = 0

    @property
    def error_count(self) -> int:
        return sum(1 for item in self.issues if item.severity == "error")

    @property
    def warning_count(self) -> int:
        return sum(1 for item in self.issues if item.severity == "warning")


def parse_curriculum_workbook(
    source: Path | bytes,
    known_room_types: set[str] | None = None,
) -> ExcelParseResult:
    """Read, normalize, and validate a curriculum Excel file against expected columns."""
    result = ExcelParseResult()
    if isinstance(source, Path):
        wb = openpyxl.load_workbook(source, data_only=True)
    else:
        wb = openpyxl.load_workbook(io.BytesIO(source), data_only=True)

    ws = wb.active
    raw_rows = list(ws.iter_rows(values_only=True))
    if not raw_rows:
        result.issues.append(ImportIssue(1, "error", "file", "Workbook is empty."))
        return result

    header_row = raw_rows[0]
    col_map: dict[str, int] = {}
    for idx, raw_header in enumerate(header_row):
        clean_h, dirty = normalize_text(raw_header)
        key = clean_h.lower()
        if key in CANONICAL_HEADERS:
            col_map[CANONICAL_HEADERS[key]] = idx
            if dirty:
                result.issues.append(
                    ImportIssue(1, "warning", clean_h, f"Header '{raw_header}' had extra whitespace; normalized to '{clean_h}'.")
                )

    required_cols = {"year", "semester", "code", "title", "ects"}
    missing_cols = sorted(required_cols - set(col_map.keys()))
    if missing_cols:
        result.issues.append(
            ImportIssue(1, "error", "headers", f"Missing required columns: {', '.join(missing_cols)}")
        )
        return result

    seen_keys: dict[tuple[int, int, str, str | None], int] = {}
    seen_codes: dict[str, list[tuple[int, int, int]]] = {}

    for row_idx, raw_row in enumerate(raw_rows[1:], start=2):
        if not any(cell is not None and str(cell).strip() != "" for cell in raw_row):
            continue
        result.total_non_empty_rows += 1

        def cell(col_name: str) -> Any:
            pos = col_map.get(col_name)
            if pos is None or pos >= len(raw_row):
                return None
            return raw_row[pos]

        # Year
        raw_year = cell("year")
        year_val: int | None = None
        if raw_year is None or str(raw_year).strip() == "":
            result.issues.append(ImportIssue(row_idx, "error", "Year", "Missing academic Year."))
        else:
            try:
                year_val = int(float(normalize_text(raw_year)[0]))
                if year_val < 1 or year_val > 7:
                    result.issues.append(ImportIssue(row_idx, "error", "Year", f"Year {year_val} must be between 1 and 7."))
                    year_val = None
            except ValueError:
                result.issues.append(ImportIssue(row_idx, "error", "Year", f"Invalid Year '{raw_year}'."))

        # Semester
        raw_sem = cell("semester")
        sem_val: int | None = None
        if raw_sem is None or str(raw_sem).strip() == "":
            result.issues.append(ImportIssue(row_idx, "error", "Semester", "Missing Semester."))
        else:
            try:
                sem_val = int(float(normalize_text(raw_sem)[0]))
                if sem_val not in (1, 2):
                    result.issues.append(ImportIssue(row_idx, "error", "Semester", f"Semester {sem_val} must be 1 or 2."))
                    sem_val = None
            except ValueError:
                result.issues.append(ImportIssue(row_idx, "error", "Semester", f"Invalid Semester '{raw_sem}'."))

        # Elective stream
        elective_clean, elective_dirty = normalize_text(cell("elective"))
        elective_stream = elective_clean.lower() if elective_clean else None
        if elective_dirty and elective_clean:
            result.issues.append(ImportIssue(row_idx, "warning", "Elective", "Trimmed extra whitespace in Elective."))

        # Course code
        code_clean, code_dirty = normalize_text(cell("code"))
        if not code_clean:
            result.issues.append(ImportIssue(row_idx, "error", "code", "Missing course code."))
        elif code_dirty:
            result.issues.append(
                ImportIssue(row_idx, "warning", "code", f"Cleaned hidden/extra whitespace in code '{code_clean}'.")
            )

        # Course title
        title_clean, title_dirty = normalize_text(cell("title"))
        if not title_clean:
            result.issues.append(ImportIssue(row_idx, "error", "Title", "Missing course title."))
        elif title_dirty:
            result.issues.append(
                ImportIssue(row_idx, "warning", "Title", f"Cleaned hidden/extra whitespace in title '{title_clean}'.")
            )

        # ECTS (handles numbers stored as text with NBSP)
        raw_ects = cell("ects")
        ects_val: int | None = None
        if raw_ects is None or str(raw_ects).strip() == "":
            result.issues.append(ImportIssue(row_idx, "error", "ECTS", "Missing ECTS value."))
        else:
            if isinstance(raw_ects, str):
                ects_clean, _ = normalize_text(raw_ects)
                result.issues.append(
                    ImportIssue(row_idx, "warning", "ECTS", f"ECTS stored as text ({raw_ects!r}); converted to number.")
                )
            else:
                ects_clean = str(raw_ects).strip()
            try:
                ects_float = float(ects_clean)
                ects_val = int(round(ects_float))
                if ects_val <= 0:
                    result.issues.append(ImportIssue(row_idx, "error", "ECTS", f"ECTS must be positive (got {raw_ects})."))
                    ects_val = None
            except ValueError:
                result.issues.append(ImportIssue(row_idx, "error", "ECTS", f"Non-numeric ECTS '{raw_ects}'."))

        # Label -> required_room_type
        label_clean, label_dirty = normalize_text(cell("label"))
        room_type = label_clean.lower() if label_clean else "general"
        if label_dirty and label_clean:
            result.issues.append(ImportIssue(row_idx, "warning", "Label", "Trimmed whitespace in Label."))
        if known_room_types and room_type not in known_room_types and room_type != "none":
            result.issues.append(
                ImportIssue(
                    row_idx,
                    "warning",
                    "Label",
                    f"Room type '{room_type}' is not currently configured; it will be registered as a custom type.",
                )
            )

        # Teacher
        teacher_clean, teacher_dirty = normalize_text(cell("teacher"))
        teacher_name = teacher_clean if teacher_clean else None
        if teacher_dirty and teacher_clean:
            result.issues.append(ImportIssue(row_idx, "warning", "Teacher", "Cleaned whitespace in Teacher name."))

        if year_val is None or sem_val is None or not code_clean or not title_clean or ects_val is None:
            continue

        dedup_key = (year_val, sem_val, code_clean.lower(), elective_stream)
        if dedup_key in seen_keys:
            result.issues.append(
                ImportIssue(
                    row_idx,
                    "error",
                    "code",
                    f"Duplicate course '{code_clean}' in Year {year_val} Semester {sem_val} (first seen on row {seen_keys[dedup_key]}).",
                )
            )
            continue
        seen_keys[dedup_key] = row_idx

        code_norm = code_clean.lower()
        if code_norm in seen_codes:
            prev = seen_codes[code_norm][0]
            result.issues.append(
                ImportIssue(
                    row_idx,
                    "warning",
                    "code",
                    f"Course code '{code_clean}' also appears in Year {prev[1]} Semester {prev[2]} (row {prev[0]}).",
                )
            )
        seen_codes.setdefault(code_norm, []).append((row_idx, year_val, sem_val))

        result.rows.append(
            ParsedCourseRow(
                row_number=row_idx,
                year=year_val,
                semester=sem_val,
                elective_stream=elective_stream,
                code=code_clean,
                title=title_clean,
                ects=ects_val,
                required_room_type=room_type,
                teacher_name=teacher_name,
                color=pick_course_color(code_clean),
            )
        )

    return result


def export_courses_workbook(courses: list[dict[str, Any]]) -> bytes:
    """Export current courses to an Excel .xlsx workbook matching the standard curriculum format."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "subjects"

    headers = ["Year", "Semester", "Elective", "code", "Title", "ECTS", "Label", "Teacher"]
    ws.append(headers)
    header_fill = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)
    for col_idx in range(1, len(headers) + 1):
        c = ws.cell(row=1, column=col_idx)
        c.fill = header_fill
        c.font = header_font

    for course in courses:
        label = course.get("required_room_type", "general")
        ws.append(
            [
                course["year"],
                course["semester"],
                course.get("elective_stream") or None,
                course["code"],
                course["title"],
                course["ects"],
                None if label == "general" else label,
                course.get("teacher_name") or None,
            ]
        )

    widths = [8, 10, 16, 14, 44, 8, 14, 24]
    for idx, width in enumerate(widths, start=1):
        col_letter = openpyxl.utils.get_column_letter(idx)
        ws.column_dimensions[col_letter].width = width

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
