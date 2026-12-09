"""Phase 3 tests: admin shell, analytics, pagination, bulk actions, duplicates, refunds, batches, versioning, exports."""

import io
from openpyxl import load_workbook

from db import get_session
from models import AuditLog, Batch, EmailTemplate, Programme, Registration
from tests.conftest import login_staff


def test_overview_metrics_reconcile_with_records(client):
    login_staff(client, "viewer@hnnoix.test")
    r = client.get("/admin/overview")
    assert r.status_code == 200
    html = r.data.decode("utf-8")
    assert "As of " in html

    api = client.get("/admin/api/overview").get_json()
    assert api["total_registrations"] == 4
    assert api["paid"] == 2
    assert api["revenue_collected"] == 27000  # 9000 + 18000 from seeded Paid rows
    assert api["conversion_rate"] == 50.0


def test_duplicate_warning_banner_and_internal_notes(client):
    # Create a second registration sharing mobile with HNX-CS-0001 (9123456789)
    session = get_session()
    try:
        session.add(
            Registration(
                registration_id="HNX-CS-0099",
                category="college",
                programme="Certified Inventor Fellowship",
                fee=18000,
                full_name="Duplicate Candidate",
                dob="2005-09-22",
                age=21,
                email="dup.test@example.invalid",
                mobile="9123456789",
                form_data='{"state": "Kerala"}',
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

    login_staff(client, "coord@hnnoix.test")
    r_detail = client.get("/admin/registrations/HNX-CS-0099")
    assert r_detail.status_code == 200
    assert b"Possible Duplicate Detected" in r_detail.data
    assert b"HNX-CS-0001" in r_detail.data

    r_note = client.post(
        "/admin/registrations/HNX-CS-0099/notes",
        data={"note": "Verified different student sharing family phone."},
        follow_redirects=True,
    )
    assert r_note.status_code == 200
    assert b"Verified different student sharing family phone." in r_note.data


def test_bulk_actions_and_batch_waitlist_promotion(client):
    login_staff(client, "academy@hnnoix.test")

    # Create a new batch with capacity 1 and auto_promote_waitlist=True
    r_batch = client.post(
        "/admin/batches",
        data={
            "code": "HNX-TEST-01",
            "name": "Test Cohort",
            "programme": "Certified Inventor Fellowship",
            "category": "college",
            "mode": "Weekend – Live Online",
            "start_date": "2026-02-01",
            "end_date": "2026-05-01",
            "capacity": "1",
            "auto_promote_waitlist": "on",
        },
        follow_redirects=True,
    )
    assert r_batch.status_code == 200
    assert b"HNX-TEST-01" in r_batch.data

    session = get_session()
    try:
        batch = session.query(Batch).filter(Batch.code == "HNX-TEST-01").first()
        reg = session.query(Registration).filter(Registration.registration_id == "HNX-CS-0001").first()
        reg.batch_id = batch.id
        reg.enrolment_status = "Waitlisted"
        session.commit()
        batch_id = batch.id
    finally:
        session.close()

    # Manual waitlist promotion moves Paid HNX-CS-0001 -> Confirmed
    r_prom = client.post(f"/admin/batches/{batch_id}/promote", follow_redirects=True)
    assert r_prom.status_code == 200
    assert b"Promoted HNX-CS-0001" in r_prom.data

    # Bulk confirm skips unpaid HNX-FR-0001 and confirms nothing invalid
    r_bulk = client.post(
        "/admin/registrations/bulk",
        data={"bulk_action": "confirm", "selected_ids": ["HNX-FR-0001"]},
        follow_redirects=True,
    )
    assert r_bulk.status_code == 200
    assert b"1 skipped" in r_bulk.data


def test_finance_refund_workflow_and_audit(client):
    login_staff(client, "finance@hnnoix.test")

    # Initiate refund on Paid HNX-CS-0001
    r_init = client.post(
        "/admin/finance/refund/HNX-CS-0001",
        data={"refund_type": "Full", "reason": "Student withdrew 10 days before cohort"},
        follow_redirects=True,
    )
    assert r_init.status_code == 200
    assert b"Refund Initiated" in r_init.data

    # Approve refund -> Refunded + audit log
    session = get_session()
    try:
        from models import RefundRequest
        rf = session.query(RefundRequest).filter(RefundRequest.registration_id == "HNX-CS-0001").first()
        rf_id = rf.id
    finally:
        session.close()

    r_approve = client.post(
        f"/admin/finance/refund/{rf_id}/decision",
        data={"decision": "approve", "reason": "Verified pre-cohort withdrawal"},
        follow_redirects=True,
    )
    assert r_approve.status_code == 200

    session = get_session()
    try:
        reg = session.query(Registration).filter(Registration.registration_id == "HNX-CS-0001").first()
        assert reg.payment_status == "Refunded"
        audit = session.query(AuditLog).filter(AuditLog.action == "refund", AuditLog.record_id == "HNX-CS-0001").first()
        assert audit is not None
    finally:
        session.close()


def test_programme_fee_versioning_and_communications(client):
    login_staff(client, "academy@hnnoix.test")
    session = get_session()
    try:
        prog = session.query(Programme).filter(Programme.category == "college", Programme.is_active.is_(True)).first()
        prog_id = prog.id
        tmpl = session.query(EmailTemplate).filter(EmailTemplate.template_key == "registration_received").first()
        tmpl_id = tmpl.id
    finally:
        session.close()

    r_fee = client.post(
        "/admin/programmes",
        data={
            "action": "update_fee",
            "programme_id": str(prog_id),
            "fee": "21000",
            "gst_rate": "18",
            "gst_treatment": "inclusive",
            "effective_from": "2027-01-01",
        },
        follow_redirects=True,
    )
    assert r_fee.status_code == 200
    assert b"v2" in r_fee.data

    # Historical registration HNX-CS-0001 fee remains 18000
    session = get_session()
    try:
        old_reg = session.query(Registration).filter(Registration.registration_id == "HNX-CS-0001").first()
        assert old_reg.fee == 18000
    finally:
        session.close()

    r_comm = client.post(
        "/admin/communications",
        data={
            "template_id": str(tmpl_id),
            "subject_template": "HNNOIX Application Received – {registration_id}",
            "body_intro": "Updated privacy-safe intro.",
        },
        follow_redirects=True,
    )
    assert r_comm.status_code == 200
    assert b"Updated template" in r_comm.data


def test_authorized_csv_and_xlsx_exports_exclude_sensitive_by_default_and_audit(client):
    # Coordinator & Management Viewer cannot export
    login_staff(client, "coord@hnnoix.test")
    assert client.get("/admin/export?scope=registrations&format=csv").status_code == 403
    client.post("/admin/logout")

    login_staff(client, "viewer@hnnoix.test")
    assert client.get("/admin/export?scope=registrations&format=xlsx").status_code == 403
    client.post("/admin/logout")

    # Academy Admin can export CSV & XLSX; sensitive fields excluded by default
    login_staff(client, "academy@hnnoix.test")
    r_csv = client.get("/admin/export?scope=registrations&format=csv")
    assert r_csv.status_code == 200
    csv_text = r_csv.data.decode("utf-8-sig")
    assert "Registration ID,Name,Category" in csv_text
    assert ",Email,Mobile,DOB" not in csv_text

    r_xlsx = client.get("/admin/export?scope=registrations&format=xlsx")
    assert r_xlsx.status_code == 200
    wb = load_workbook(io.BytesIO(r_xlsx.data))
    headers = [cell.value for cell in wb.active[1]]
    assert "Registration ID" in headers
    assert "Email" not in headers and "Mobile" not in headers

    session = get_session()
    try:
        exports = session.query(AuditLog).filter(AuditLog.action == "export").all()
        assert len(exports) == 2
    finally:
        session.close()
