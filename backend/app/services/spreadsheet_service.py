"""CSV and Excel import/export helpers for scheduling data."""

from __future__ import annotations

import csv
import io
import json
import math
import re
from dataclasses import dataclass, field
from typing import Any

import openpyxl
from openpyxl.styles import Font, PatternFill

from app.services.excel_service import normalize_text


@dataclass(frozen=True)
class Column:
    name: str
    kind: str = "text"
    required: bool = False
    default: Any = None


@dataclass
class SpreadsheetParseResult:
    rows: list[dict[str, Any]] = field(default_factory=list)
    errors: list[dict[str, Any]] = field(default_factory=list)
    total_rows: int = 0


SCHEMAS: dict[str, tuple[Column, ...]] = {
    "rooms": (
        Column("Name", required=True),
        Column("Room Type", required=True),
        Column("Capacity", "int", required=True),
        Column("Active", "bool", default=True),
        Column("Notes"),
    ),
    "teachers": (
        Column("Name", required=True),
        Column("Email"),
        Column("Max Hours Per Day", "float", default=6.0),
        Column("Availability", "json", default="{}"),
        Column("Active", "bool", default=True),
        Column("Notes"),
    ),
    "sections": (
        Column("Year", "int", required=True),
        Column("Name", required=True),
        Column("Stream"),
        Column("Student Count", "int", required=True),
        Column("Active", "bool", default=True),
        Column("Sort Order", "int", default=0),
    ),
    "sessions": (
        Column("Schedule ID", "int", required=True),
        Column("Course Code", required=True),
        Column("Course Title", required=True),
        Column("Course Color", default="#4f46e5"),
        Column("Section Year", "int", required=True),
        Column("Section Label", required=True),
        Column("Sections", "json", default="[]"),
        Column("Day", required=True),
        Column("Slot Code", required=True),
        Column("Slot Label", required=True),
        Column("Start Time", required=True),
        Column("End Time", required=True),
        Column("Room", required=True),
        Column("Room Type", required=True),
        Column("Teacher", default="TBA"),
        Column("Student Count", "int", default=0),
        Column("Locked", "bool", default=False),
    ),
}

TEXT_LIMITS = {
    ("rooms", "Name"): 64,
    ("rooms", "Room Type"): 64,
    ("rooms", "Notes"): 255,
    ("teachers", "Name"): 128,
    ("teachers", "Email"): 128,
    ("teachers", "Notes"): 255,
    ("sections", "Name"): 64,
    ("sections", "Stream"): 64,
    ("sessions", "Course Code"): 64,
    ("sessions", "Course Title"): 255,
    ("sessions", "Course Color"): 16,
    ("sessions", "Section Label"): 128,
    ("sessions", "Day"): 16,
    ("sessions", "Slot Code"): 32,
    ("sessions", "Slot Label"): 64,
    ("sessions", "Start Time"): 8,
    ("sessions", "End Time"): 8,
    ("sessions", "Room"): 64,
    ("sessions", "Room Type"): 64,
    ("sessions", "Teacher"): 128,
}


def _parse_value(raw: Any, column: Column) -> Any:
    value, _ = normalize_text(raw)
    if not value:
        if column.required:
            raise ValueError("This value is required.")
        return column.default
    if column.kind == "int":
        number = int(value)
        if number < 0:
            raise ValueError("Must be zero or greater.")
        return number
    if column.kind == "float":
        number = float(value)
        if not math.isfinite(number) or not 1 <= number <= 12:
            raise ValueError("Must be between 1 and 12.")
        return number
    if column.kind == "bool":
        truthy = {"true", "yes", "1", "active"}
        falsy = {"false", "no", "0", "inactive"}
        if value.casefold() in truthy:
            return True
        if value.casefold() in falsy:
            return False
        raise ValueError("Use true/false, yes/no, or 1/0.")
    if column.kind == "json":
        parsed = json.loads(value)
        if column.name == "Availability":
            if not isinstance(parsed, dict) or any(
                not isinstance(day, str)
                or not isinstance(codes, list)
                or any(not isinstance(code, str) for code in codes)
                for day, codes in parsed.items()
            ):
                raise ValueError("Availability must be a JSON map of day names to slot-code lists.")
        elif column.name == "Sections" and (
            not isinstance(parsed, list) or any(not isinstance(name, str) for name in parsed)
        ):
            raise ValueError("Sections must be a JSON list of section names.")
        return parsed
    return value


def parse_spreadsheet(content: bytes, filename: str, kind: str) -> SpreadsheetParseResult:
    """Parse CSV or XLSX rows, retaining valid rows while reporting invalid ones."""
    if kind not in SCHEMAS:
        raise ValueError("Unsupported spreadsheet type.")
    suffix = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if suffix == "csv":
        try:
            raw_rows = list(csv.reader(io.StringIO(content.decode("utf-8-sig"), newline="")))
        except (UnicodeDecodeError, csv.Error) as exc:
            raise ValueError(f"Could not read CSV file: {exc}") from exc
    elif suffix == "xlsx":
        workbook = None
        try:
            workbook = openpyxl.load_workbook(io.BytesIO(content), data_only=True, read_only=True)
            raw_rows = [list(row) for row in workbook.active.iter_rows(values_only=True)]
        except Exception as exc:
            raise ValueError(f"Could not read Excel workbook: {exc}") from exc
        finally:
            if workbook is not None:
                workbook.close()
    else:
        raise ValueError("Only .csv and .xlsx files are supported.")

    result = SpreadsheetParseResult()
    if not raw_rows or not any(cell is not None and str(cell).strip() for cell in raw_rows[0]):
        result.errors.append({"row_number": 1, "message": "File is empty or has no header row."})
        return result

    columns = SCHEMAS[kind]
    headers: dict[str, int] = {}
    for index, raw_header in enumerate(raw_rows[0]):
        header = normalize_text(raw_header)[0].casefold()
        if header:
            headers[header] = index
    missing = [column.name for column in columns if column.required and column.name.casefold() not in headers]
    if missing:
        result.errors.append(
            {"row_number": 1, "message": f"Missing required columns: {', '.join(missing)}."}
        )
        return result

    for row_number, raw_row in enumerate(raw_rows[1:], start=2):
        if not any(cell is not None and str(cell).strip() for cell in raw_row):
            continue
        result.total_rows += 1
        parsed: dict[str, Any] = {"_row_number": row_number}
        row_errors: list[str] = []
        for column in columns:
            index = headers.get(column.name.casefold())
            raw_value = raw_row[index] if index is not None and index < len(raw_row) else None
            try:
                parsed[column.name] = _parse_value(raw_value, column)
            except (ValueError, TypeError, json.JSONDecodeError) as exc:
                row_errors.append(f"{column.name}: {exc}")
        if kind == "rooms" and "Capacity" in parsed and not 1 <= parsed["Capacity"] <= 1000:
            row_errors.append("Capacity: Must be between 1 and 1000.")
        if kind == "sections":
            if parsed.get("Year") is not None and not 1 <= parsed["Year"] <= 7:
                row_errors.append("Year: Must be between 1 and 7.")
            if parsed.get("Student Count") is not None and parsed["Student Count"] > 500:
                row_errors.append("Student Count: Must be 500 or less.")
        if kind == "sessions" and parsed.get("Schedule ID", 0) < 1:
            row_errors.append("Schedule ID: Must be greater than zero.")
        for field_name, max_length in (
            (column.name, TEXT_LIMITS[(kind, column.name)])
            for column in columns
            if (kind, column.name) in TEXT_LIMITS
        ):
            value = parsed.get(field_name)
            if value is not None and len(value) > max_length:
                row_errors.append(f"{field_name}: Must be {max_length} characters or fewer.")
        if kind == "rooms" and "Room Type" in parsed:
            if not re.sub(r"[^a-z0-9_-]+", "-", parsed["Room Type"].lower()).strip("-"):
                row_errors.append("Room Type: Must contain a valid identifier.")
        if row_errors:
            result.errors.append({"row_number": row_number, "message": " ".join(row_errors)})
        else:
            result.rows.append(parsed)

    unique_fields = {
        "rooms": ("Name",),
        "teachers": ("Name",),
        "sections": ("Year", "Name"),
        "sessions": ("Schedule ID", "Course Code", "Section Label", "Day", "Slot Code"),
    }[kind]
    seen: dict[tuple[str, ...], int] = {}
    valid_rows: list[dict[str, Any]] = []
    for row in result.rows:
        key = tuple(str(row[field]).strip().casefold() for field in unique_fields)
        if key in seen:
            result.errors.append(
                {
                    "row_number": row["_row_number"],
                    "message": f"Duplicate natural key; first seen on row {seen[key]}.",
                }
            )
        else:
            seen[key] = row["_row_number"]
            valid_rows.append(row)
    result.rows = valid_rows
    return result


def export_spreadsheet(rows: list[dict[str, Any]], columns: tuple[Column, ...], file_format: str) -> bytes:
    """Serialize rows using the same stable headers for XLSX and CSV."""
    headers = [column.name for column in columns]
    values = [
        [
            json.dumps(row.get(header), ensure_ascii=False)
            if isinstance(row.get(header), (dict, list))
            else row.get(header)
            for header in headers
        ]
        for row in rows
    ]
    if file_format == "csv":
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(headers)
        writer.writerows(values)
        return output.getvalue().encode("utf-8")
    if file_format != "xlsx":
        raise ValueError("Format must be 'xlsx' or 'csv'.")

    workbook = openpyxl.Workbook()
    worksheet = workbook.active
    worksheet.title = "Data"
    worksheet.append(headers)
    header_fill = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)
    for cell in worksheet[1]:
        cell.fill = header_fill
        cell.font = header_font
    for row in values:
        worksheet.append(row)
    for column_cells in worksheet.columns:
        width = min(max(len(str(cell.value or "")) for cell in column_cells) + 2, 48)
        worksheet.column_dimensions[column_cells[0].column_letter].width = max(width, 12)
    output = io.BytesIO()
    workbook.save(output)
    return output.getvalue()
