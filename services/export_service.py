"""
Authorized CSV and XLSX export service.
Sensitive personal fields (email, mobile, dob) are excluded by default,
and every export must be recorded in audit_logs by the caller.
"""

import csv
import io
from openpyxl import Workbook

from services.auth_service import ROLE_ACADEMY_ADMIN, ROLE_SUPER_ADMIN

FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _safe_cell(val):
    if val is None:
        return ""
    s = str(val)
    if s and s[0] in FORMULA_PREFIXES:
        return "'" + s
    return s


def build_export_rows(registrations, *, role: str, scope: str = "registrations", include_sensitive: bool = False):
    """Build (headers, rows) excluding sensitive fields unless explicitly authorized."""
    allow_sensitive = include_sensitive and role in (ROLE_SUPER_ADMIN, ROLE_ACADEMY_ADMIN)

    if scope == "finance":
        headers = [
            "Registration ID",
            "Category",
            "Programme",
            "Base Fee (INR)",
            "Discount (INR)",
            "GST (INR)",
            "Total Payable (INR)",
            "Payment Status",
            "Receipt Number",
            "Enrolment Status",
            "Created At",
        ]
        rows = [
            [
                _safe_cell(r.get("registration_id")),
                _safe_cell(r.get("category_title")),
                _safe_cell(r.get("programme")),
                r.get("base_fee") or r.get("fee"),
                r.get("discount_amount") or 0,
                r.get("gst_amount") or 0,
                r.get("fee"),
                _safe_cell(r.get("payment_status")),
                _safe_cell(r.get("receipt_number") or ""),
                _safe_cell(r.get("enrolment_status")),
                _safe_cell(r.get("created_at")),
            ]
            for r in registrations
        ]
        return headers, rows

    headers = [
        "Registration ID",
        "Name",
        "Category",
        "Programme",
        "Fee (INR)",
        "Payment Status",
        "Enrolment Status",
        "Batch ID",
        "Created At",
    ]
    if allow_sensitive:
        headers.extend(["Email", "Mobile", "DOB"])

    rows = []
    for r in registrations:
        row = [
            _safe_cell(r.get("registration_id")),
            _safe_cell(r.get("full_name")),
            _safe_cell(r.get("category_title")),
            _safe_cell(r.get("programme")),
            r.get("fee"),
            _safe_cell(r.get("payment_status")),
            _safe_cell(r.get("enrolment_status")),
            _safe_cell(r.get("batch_code") or ""),
            _safe_cell(r.get("created_at")),
        ]
        if allow_sensitive:
            row.extend(
                [
                    _safe_cell(r.get("email")),
                    _safe_cell(r.get("mobile")),
                    _safe_cell(r.get("dob") or ""),
                ]
            )
        rows.append(row)
    return headers, rows


def render_csv_bytes(headers, rows) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(headers)
    writer.writerows(rows)
    return buf.getvalue().encode("utf-8-sig")


def render_xlsx_bytes(headers, rows, sheet_title: str = "Registrations") -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = sheet_title[:31]
    ws.append(headers)
    for row in rows:
        ws.append(row)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
