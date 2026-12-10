"""Area 7 QA Tests: Audit log completeness, secret scrubbing, and immutability."""

from db import get_session
from models import AuditLog
from tests.conftest import login_staff


def test_qa_7_1_audit_log_records_all_required_events_and_no_secrets(client):
    # Failed login + successful login
    client.post("/admin/login", data={"email": "coord@hnnoix.test", "password": "wrong"})
    login_staff(client, "coord@hnnoix.test")
    # Minor view
    client.get("/admin/registrations/HNX-JR-0001")
    # Status change
    client.post("/admin/api/registrations/HNX-JR-0001/status", json={"enrolment_status": "Completed", "reason": "Finished"})
    client.post("/admin/logout")

    # Export & Role change
    login_staff(client, "super@hnnoix.test")
    client.get("/admin/export?scope=registrations&format=csv")
    session = get_session()
    try:
        from models import StaffUser
        coord = session.query(StaffUser).filter(StaffUser.email == "coord@hnnoix.test").first()
        coord_id = coord.id
    finally:
        session.close()
    client.post("/admin/staff", data={"action": "update_role", "staff_id": str(coord_id), "role": "Management Viewer"})

    session = get_session()
    try:
        actions = {row.action for row in session.query(AuditLog).all()}
        for expected in ("login_failed", "login_success", "minor_record_view", "status_change", "export", "role_change"):
            assert expected in actions

        # No plaintext passwords or TOTP secrets in audit log
        for row in session.query(AuditLog).all():
            blob = f"{row.old_value or ''} {row.new_value or ''} {row.reason or ''}"
            assert "StrongPass!123" not in blob
            assert "rzp_test_secret" not in blob
    finally:
        session.close()


def test_qa_7_2_audit_logs_immutable_via_http(client):
    login_staff(client, "super@hnnoix.test")
    for method in ("POST", "PUT", "PATCH", "DELETE"):
        r = client.open("/admin/audit-logs", method=method)
        assert r.status_code == 405
        r_api = client.open("/admin/api/audit-logs", method=method)
        assert r_api.status_code == 405
