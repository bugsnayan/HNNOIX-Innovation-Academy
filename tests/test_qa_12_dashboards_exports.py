"""Area 12 QA Tests: Independent SQL reconciliation, pagination, filters, and CSV/XLSX formula injection."""

import io
from openpyxl import load_workbook
from sqlalchemy import text

from db import get_session
from models import Registration
from tests.conftest import login_staff


def test_qa_12_1_independent_sql_reconciliation_with_overview_api(client):
    login_staff(client, "viewer@hnnoix.test")
    api = client.get("/admin/api/overview").get_json()

    session = get_session()
    try:
        total = session.execute(text("SELECT COUNT(*) FROM registrations")).scalar()
        paid = session.execute(text("SELECT COUNT(*) FROM registrations WHERE payment_status = 'Paid'")).scalar()
        pending = session.execute(text("SELECT COUNT(*) FROM registrations WHERE payment_status = 'Payment Pending'")).scalar()
        failed = session.execute(text("SELECT COUNT(*) FROM registrations WHERE payment_status = 'Payment Failed'")).scalar()
        confirmed = session.execute(text("SELECT COUNT(*) FROM registrations WHERE enrolment_status = 'Confirmed'")).scalar()
        waitlisted = session.execute(text("SELECT COUNT(*) FROM registrations WHERE enrolment_status = 'Waitlisted'")).scalar()
        revenue = session.execute(text("SELECT COALESCE(SUM(fee), 0) FROM registrations WHERE payment_status = 'Paid'")).scalar()
    finally:
        session.close()

    assert api["total_registrations"] == total
    assert api["paid"] == paid
    assert api["pending_payment"] == pending
    assert api["failed_payment"] == failed
    assert api["confirmed"] == confirmed
    assert api["waitlisted"] == waitlisted
    assert api["revenue_collected"] == revenue


def test_qa_12_2_pagination_empty_and_last_page(client):
    login_staff(client, "coord@hnnoix.test")

    # Empty filter result
    r_empty = client.get("/admin?q=DOES_NOT_EXIST_XYZ")
    assert r_empty.status_code == 200
    assert b"No registrations match" in r_empty.data

    # Requesting page=999 clamps cleanly to last page without crash
    r_last = client.get("/admin?page=999")
    assert r_last.status_code == 200
    assert b"Page 1 of 1" in r_last.data


def test_qa_12_3_export_handles_commas_and_prevents_formula_injection(client):
    session = get_session()
    try:
        session.add(
            Registration(
                registration_id="HNX-IP-0077",
                category="professional",
                programme="Certified Inventor Fellowship",
                fee=30000,
                full_name='=CMD("calc"), "Comma, Name"',
                email="formula@example.invalid",
                mobile="9876543210",
                form_data='{"state": "Delhi"}',
                consent_version="v1.0",
                consent_timestamp="2026-12-09 10:00:00",
                payment_status="Paid",
                enrolment_status="Submitted",
                created_at="2026-12-09 10:00:00",
            )
        )
        session.commit()
    finally:
        session.close()

    login_staff(client, "academy@hnnoix.test")
    r_csv = client.get("/admin/export?scope=registrations&format=csv")
    assert r_csv.status_code == 200
    csv_text = r_csv.data.decode("utf-8-sig")
    assert "'=CMD(" in csv_text

    r_xlsx = client.get("/admin/export?scope=registrations&format=xlsx")
    wb = load_workbook(io.BytesIO(r_xlsx.data))
    names = [row[1] for row in wb.active.iter_rows(min_row=2, values_only=True)]
    assert any(str(n).startswith("'=CMD(") for n in names)
