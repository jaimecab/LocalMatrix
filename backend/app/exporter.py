"""Excel (.xlsx) and CSV exporter with Matrix + Audit_Citations sheets."""

from __future__ import annotations

import csv
import io
import sqlite3

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter


def _safe_cell(val):
    """Neutralize CSV/Excel formula injection for untrusted strings (incl. leading whitespace/newlines)."""
    if isinstance(val, str):
        stripped = val.lstrip(" \t\r\n")
        if stripped and stripped[0] in ("=", "+", "-", "@"):
            return "'" + val
        if val and val[0] in ("\t", "\r", "\n"):
            return "'" + val
    return val


def _load_matrix(conn: sqlite3.Connection, project_id: int):
    project = conn.execute("SELECT id, name FROM projects WHERE id=?", (project_id,)).fetchone()
    docs = conn.execute(
        "SELECT id, filename, page_count FROM documents WHERE project_id=? ORDER BY id ASC",
        (project_id,),
    ).fetchall()
    cols = conn.execute(
        "SELECT id, name, data_type FROM columns WHERE project_id=? ORDER BY position ASC, id ASC",
        (project_id,),
    ).fetchall()
    cells = conn.execute(
        "SELECT c.* FROM cells c JOIN documents d ON d.id = c.doc_id WHERE d.project_id=?",
        (project_id,),
    ).fetchall()
    cell_map = {(int(c["doc_id"]), int(c["col_id"])): c for c in cells}
    return project, docs, cols, cell_map


def export_project_xlsx(conn: sqlite3.Connection, project_id: int) -> bytes:
    _project, docs, cols, cell_map = _load_matrix(conn, project_id)
    wb = Workbook()

    # Styles
    header_fill = PatternFill("solid", fgColor="0F172A")
    header_font = Font(color="FFFFFF", bold=True, size=10)
    mismatch_fill = PatternFill("solid", fgColor="FEE2E2")
    mismatch_font = Font(color="991B1B", bold=True)
    ok_fill = PatternFill("solid", fgColor="DCFCE7")
    low_fill = PatternFill("solid", fgColor="FEF3C7")

    # Sheet 1: Matrix
    ws = wb.active
    ws.title = "Matrix"
    headers = ["Document", "Pages"] + [_safe_cell(str(c["name"])) for c in cols] + ["Audit Status"]
    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="left", vertical="center")

    for r_idx, doc in enumerate(docs, start=2):
        doc_id = int(doc["id"])
        row_values = [_safe_cell(str(doc["filename"])), int(doc["page_count"])]
        has_mismatch = False
        has_ok = False
        for c in cols:
            entry = cell_map.get((doc_id, int(c["id"])))
            if entry:
                if entry["normalized_number"] is not None and c["data_type"] in {"currency", "number"}:
                    row_values.append(float(entry["normalized_number"]))
                else:
                    row_values.append(_safe_cell(str(entry["value"])))
                if entry["validation_flag"] == "mismatch":
                    has_mismatch = True
                elif entry["validation_flag"] == "ok":
                    has_ok = True
            else:
                row_values.append("")
        status_label = "MISMATCH" if has_mismatch else ("VERIFIED" if has_ok else "REVIEW")
        row_values.append(status_label)
        ws.append(row_values)

        # Apply conditional fills
        for c_offset, c in enumerate(cols, start=3):
            entry = cell_map.get((doc_id, int(c["id"])))
            xl_cell = ws.cell(row=r_idx, column=c_offset)
            if entry and entry["validation_flag"] == "mismatch":
                xl_cell.fill = mismatch_fill
                xl_cell.font = mismatch_font
            elif entry and entry["confidence"] == "low" and entry["value"]:
                xl_cell.fill = low_fill
            elif entry and entry["validation_flag"] == "ok":
                xl_cell.fill = ok_fill

        status_cell = ws.cell(row=r_idx, column=len(headers))
        if has_mismatch:
            status_cell.fill = mismatch_fill
            status_cell.font = mismatch_font
        elif has_ok:
            status_cell.fill = ok_fill

    ws.freeze_panes = "B2"

    # Sheet 2: Audit_Citations
    ws_audit = wb.create_sheet("Audit_Citations")
    audit_headers = [
        "Document",
        "Column",
        "Value",
        "Normalized Number",
        "Confidence",
        "Verified",
        "Page",
        "Verbatim Quote",
        "Validation Flag",
        "Validation Note",
    ]
    ws_audit.append(audit_headers)
    for col_idx in range(1, len(audit_headers) + 1):
        cell = ws_audit.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font

    for doc in docs:
        doc_id = int(doc["id"])
        for c in cols:
            entry = cell_map.get((doc_id, int(c["id"])))
            if not entry:
                continue
            ws_audit.append(
                [
                    _safe_cell(str(doc["filename"])),
                    _safe_cell(str(c["name"])),
                    _safe_cell(str(entry["value"])),
                    entry["normalized_number"],
                    _safe_cell(str(entry["confidence"])),
                    "Yes" if entry["verified"] else "No",
                    entry["page_no"],
                    _safe_cell(str(entry["quote"])),
                    _safe_cell(str(entry["validation_flag"])),
                    _safe_cell(str(entry["validation_msg"])),
                ]
            )

    ws_audit.freeze_panes = "A2"

    # Auto-fit columns cleanly
    for sheet in (ws, ws_audit):
        for col in sheet.columns:
            col_letter = get_column_letter(col[0].column)
            max_len = max((len(str(cell.value or "")) for cell in col), default=10)
            sheet.column_dimensions[col_letter].width = min(max(max_len + 3, 12), 48)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def export_project_csv(conn: sqlite3.Connection, project_id: int) -> str:
    _project, docs, cols, cell_map = _load_matrix(conn, project_id)
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow([_safe_cell("Document"), _safe_cell("Pages")] + [_safe_cell(str(c["name"])) for c in cols])
    for doc in docs:
        doc_id = int(doc["id"])
        row = [_safe_cell(str(doc["filename"])), int(doc["page_count"])]
        for c in cols:
            entry = cell_map.get((doc_id, int(c["id"])))
            row.append(_safe_cell(str(entry["value"])) if entry else "")
        writer.writerow(row)
    return out.getvalue()
