"""A4 Landscape PDF timetable generator matching the printable web layout via ReportLab."""

from __future__ import annotations

import io
from collections import defaultdict
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

DAY_LABELS = {
    "mon": "Monday",
    "tue": "Tuesday",
    "wed": "Wednesday",
    "thu": "Thursday",
    "fri": "Friday",
    "sat": "Saturday",
    "sun": "Sunday",
}


def _hex_to_tint(hex_color: str, blend: float = 0.84) -> colors.Color:
    """Blend a course hex color with white for crisp, readable A4 print blocks."""
    h = hex_color.lstrip("#")
    if len(h) != 6:
        return colors.HexColor("#eef2ff")
    r = int(h[0:2], 16) / 255.0
    g = int(h[2:4], 16) / 255.0
    b = int(h[4:6], 16) / 255.0
    return colors.Color(r + (1 - r) * blend, g + (1 - g) * blend, b + (1 - b) * blend)


def _row_order_rows(sessions: list[dict[str, Any]], lunch_window: dict[str, str]) -> list[dict[str, str]]:
    """Return ordered timetable rows: Morning blocks, Lunch Break, Afternoon blocks."""
    morning_bands = [
        {"key": "M1", "label": "08:00 - 10:20", "half": "morning"},
        {"key": "M2", "label": "10:30 - 12:00", "half": "morning"},
    ]
    afternoon_bands = [
        {"key": "A1", "label": "13:30 - 15:50", "half": "afternoon"},
        {"key": "A2", "label": "16:00 - 17:30", "half": "afternoon"},
    ]
    # Detect if sessions have custom time bands beyond M1/M2/A1/A2
    extra_m = sorted(
        {
            (s["start_time"], s["end_time"], s["slot_code"])
            for s in sessions
            if s["start_time"] < "12:00" and s["slot_code"] not in ("M1", "M2", "M_FULL")
        }
    )
    extra_a = sorted(
        {
            (s["start_time"], s["end_time"], s["slot_code"])
            for s in sessions
            if s["start_time"] >= "12:00" and s["slot_code"] not in ("A1", "A2", "A_FULL")
        }
    )
    rows: list[dict[str, str]] = list(morning_bands)
    for st, en, code in extra_m:
        rows.append({"key": code, "label": f"{st} - {en}", "half": "morning"})
    lunch_lbl = f"{lunch_window.get('start', '12:00')} - {lunch_window.get('end', '13:30')}"
    rows.append({"key": "LUNCH", "label": lunch_lbl, "half": "lunch"})
    rows.extend(afternoon_bands)
    for st, en, code in extra_a:
        rows.append({"key": code, "label": f"{st} - {en}", "half": "afternoon"})
    return rows


def _group_sessions_for_view(
    sessions: list[dict[str, Any]],
    view: str,
) -> list[tuple[str, str, list[dict[str, Any]]]]:
    """Group sessions into [(page_title, subtitle, entity_sessions), ...] ordered cleanly."""
    grouped: dict[tuple, list[dict[str, Any]]] = defaultdict(list)

    if view == "section":
        for s in sessions:
            parts = s.get("sections") or [p.strip() for p in s["section_label"].split("&") if p.strip()]
            for sec_name in parts:
                grouped[(s["year"], sec_name)].append(s)
        ordered = sorted(grouped.keys(), key=lambda k: (k[0], k[1]))
        return [
            (
                f"Year {yr} — Section {sec}",
                f"Cohort Timetable • Year {yr}",
                grouped[(yr, sec)],
            )
            for yr, sec in ordered
        ]

    if view == "teacher":
        for s in sessions:
            tname = s["teacher_name"] or "TBA"
            grouped[(tname,)].append(s)
        return [
            (
                f"Instructor: {k[0]}",
                "Faculty Teaching Schedule",
                grouped[k],
            )
            for k in sorted(grouped.keys())
        ]

    # room
    for s in sessions:
        grouped[(s["room_type"], s["room_name"])].append(s)
    return [
        (
            f"Room {k[1]}",
            f"Room Type: {k[0].title()}",
            grouped[k],
        )
        for k in sorted(grouped.keys())
    ]


def build_schedule_pdf(
    schedule_name: str,
    academic_year: int,
    semester: int,
    working_days: list[str],
    lunch_window: dict[str, str],
    sessions: list[dict[str, Any]],
    view: str = "section",
    entity_title: str | None = None,
    entity_subtitle: str | None = None,
) -> bytes:
    """Render an A4 landscape PDF with one section, teacher, or room timetable per page."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=landscape(A4),
        leftMargin=10 * mm,
        rightMargin=10 * mm,
        topMargin=10 * mm,
        bottomMargin=10 * mm,
        title=f"{schedule_name} - {view.title()} Schedule",
    )

    title_style = ParagraphStyle(
        "HeaderTitle",
        fontName="Helvetica-Bold",
        fontSize=13,
        leading=16,
        textColor=colors.HexColor("#0f172a"),
    )
    subtitle_style = ParagraphStyle(
        "HeaderSub",
        fontName="Helvetica",
        fontSize=8.5,
        leading=11,
        textColor=colors.HexColor("#475569"),
    )
    cell_header_style = ParagraphStyle(
        "CellHeader",
        fontName="Helvetica-Bold",
        fontSize=8.5,
        leading=10,
        textColor=colors.white,
        alignment=1,
    )
    time_cell_style = ParagraphStyle(
        "TimeCell",
        fontName="Helvetica-Bold",
        fontSize=8,
        leading=10,
        textColor=colors.HexColor("#1e293b"),
    )
    block_style = ParagraphStyle(
        "BlockCell",
        fontName="Helvetica",
        fontSize=7.5,
        leading=9.5,
        textColor=colors.HexColor("#0f172a"),
        alignment=1,
    )
    lunch_style = ParagraphStyle(
        "LunchCell",
        fontName="Helvetica-Bold",
        fontSize=8,
        leading=10,
        textColor=colors.HexColor("#92400e"),
        alignment=1,
    )

    pages = (
        [(entity_title or "Selected Entity", entity_subtitle or "Timetable", sessions)]
        if entity_title
        else _group_sessions_for_view(sessions, view)
    )
    time_rows = _row_order_rows(sessions, lunch_window)
    usable_width = landscape(A4)[0] - 20 * mm
    time_col_w = 34 * mm
    day_col_w = (usable_width - time_col_w) / max(1, len(working_days))
    col_widths = [time_col_w] + [day_col_w] * len(working_days)

    story: list[Any] = []
    if not pages:
        story.append(Paragraph(f"{schedule_name} — No sessions to display.", title_style))
        doc.build(story)
        return buf.getvalue()

    for page_idx, (entity_title, entity_sub, entity_sessions) in enumerate(pages):
        if page_idx > 0:
            story.append(PageBreak())

        header_line = (
            f"{entity_title} &nbsp;|&nbsp; "
            f"<font size='9' color='#475569'>{schedule_name} ({academic_year}/{academic_year + 1} • Sem {semester})</font>"
        )
        story.append(Paragraph(header_line, title_style))
        story.append(Paragraph(entity_sub, subtitle_style))
        story.append(Spacer(1, 3 * mm))

        # Index sessions by (day, row_key)
        cell_map: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
        merged_half_spans: set[tuple[str, int]] = set()

        for s in entity_sessions:
            sc = s["slot_code"]
            if sc == "M_FULL":
                cell_map[(s["day"], "M1")].append(s)
                merged_half_spans.add((s["day"], 1))  # span M1+M2 (rows 1 & 2)
            elif sc == "A_FULL":
                cell_map[(s["day"], "A1")].append(s)
                merged_half_spans.add((s["day"], 4))  # span A1+A2 (rows 4 & 5)
            else:
                cell_map[(s["day"], sc)].append(s)

        table_data: list[list[Any]] = []
        header_row = [Paragraph("Time", cell_header_style)] + [
            Paragraph(DAY_LABELS.get(d, d.title()), cell_header_style) for d in working_days
        ]
        table_data.append(header_row)

        style_cmds: list[Any] = [
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.6, colors.HexColor("#cbd5e1")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("BACKGROUND", (0, 1), (0, -1), colors.HexColor("#f8fafc")),
        ]

        row_heights = [9 * mm]
        for r_idx, trow in enumerate(time_rows, start=1):
            if trow["key"] == "LUNCH":
                row_heights.append(8 * mm)
                lunch_row = [Paragraph(f"Lunch<br/>{trow['label']}", time_cell_style)] + [
                    Paragraph("Lunch Break", lunch_style)
                ] + [""] * (len(working_days) - 1)
                table_data.append(lunch_row)
                style_cmds.append(("SPAN", (1, r_idx), (len(working_days), r_idx)))
                style_cmds.append(("BACKGROUND", (0, r_idx), (-1, r_idx), colors.HexColor("#fef3c7")))
                continue

            row_heights.append(25 * mm)
            row_cells: list[Any] = [Paragraph(trow["label"], time_cell_style)]
            max_cell_lines = 4
            for c_idx, day in enumerate(working_days, start=1):
                # Check if covered by an extended M_FULL or A_FULL span above
                if trow["key"] == "M2" and (day, 1) in merged_half_spans:
                    row_cells.append("")
                    continue
                if trow["key"] == "A2" and (day, 4) in merged_half_spans:
                    row_cells.append("")
                    continue

                items = cell_map.get((day, trow["key"]), [])
                if not items:
                    row_cells.append("")
                    continue

                s = items[0]
                if view == "section":
                    meta = f"Room {s['room_name']} • {s['teacher_name']}"
                elif view == "teacher":
                    meta = f"Y{s['year']} Sec {s['section_label']} • Room {s['room_name']}"
                else:
                    meta = f"Y{s['year']} Sec {s['section_label']} • {s['teacher_name']}"

                time_tag = f" ({s['start_time']}-{s['end_time']})" if s["slot_code"] in ("M_FULL", "A_FULL") else ""
                est_lines = 2 + max(1, (len(s["course_title"]) + 21) // 22) + max(1, (len(meta) + 21) // 22)
                max_cell_lines = max(max_cell_lines, est_lines)
                html_text = (
                    f"<b>{s['course_code']}</b>{time_tag}<br/>"
                    f"{s['course_title']}<br/>"
                    f"<font size='7' color='#334155'>{meta}</font>"
                )
                row_cells.append(Paragraph(html_text, block_style))
                style_cmds.append(("BACKGROUND", (c_idx, r_idx), (c_idx, r_idx), _hex_to_tint(s["course_color"])))

                if s["slot_code"] == "M_FULL" and trow["key"] == "M1":
                    style_cmds.append(("SPAN", (c_idx, r_idx), (c_idx, r_idx + 1)))
                elif s["slot_code"] == "A_FULL" and trow["key"] == "A1":
                    style_cmds.append(("SPAN", (c_idx, r_idx), (c_idx, r_idx + 1)))

            # Expand row height automatically when a long title or combined-section meta wraps beyond 25mm
            row_heights[-1] = max(25 * mm, (max_cell_lines * 10.2) + 12)
            table_data.append(row_cells)

        tbl = Table(table_data, colWidths=col_widths, rowHeights=row_heights, repeatRows=1)
        tbl.setStyle(TableStyle(style_cmds))
        story.append(tbl)

    doc.build(story)
    return buf.getvalue()
