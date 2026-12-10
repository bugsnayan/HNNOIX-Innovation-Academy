"""Area 5 QA Tests: Enrolment status rules, waivers, and audit history."""

from db import get_session
from models import AuditLog, Registration
from tests.conftest import login_staff


def test_qa_5_1_enrolment_transition_matrix_and_waiver_rules(client):
    login_staff(client, "coord@hnnoix.test")

    # Cannot confirm unpaid HNX-FR-0001
    r_bad = client.post(
        "/admin/api/registrations/HNX-FR-0001/status",
        json={"enrolment_status": "Confirmed", "reason": "Manual test"},
    )
    assert r_bad.status_code == 400

    # Coordinator cannot record a waiver (Finance / Super Admin only)
    r_coord_waiver = client.post(
        "/admin/finance/waiver/HNX-FR-0001",
        data={"waiver_type": "Scholarship", "reason": "Unauthorized waiver attempt"},
    )
    assert r_coord_waiver.status_code == 403

    # Cancel HNX-FR-0001, then verify Cancelled -> Confirmed is blocked
    r_cancel = client.post(
        "/admin/api/registrations/HNX-FR-0001/status",
        json={"enrolment_status": "Cancelled", "reason": "Applicant withdrew"},
    )
    assert r_cancel.status_code == 200

    r_reconfirm = client.post(
        "/admin/api/registrations/HNX-FR-0001/status",
        json={"enrolment_status": "Confirmed", "reason": "Re-open cancelled"},
    )
    assert r_reconfirm.status_code == 400

    # Submitted -> Completed is blocked
    session = get_session()
    try:
        reg = session.query(Registration).filter(Registration.registration_id == "HNX-IP-0001").first()
        assert reg.enrolment_status == "Submitted"
    finally:
        session.close()
    r_skip = client.post(
        "/admin/api/registrations/HNX-IP-0001/status",
        json={"enrolment_status": "Completed", "reason": "Skip steps"},
    )
    assert r_skip.status_code == 400

    # Check audit log contains actor, old/new value, reason, timestamp
    session = get_session()
    try:
        audit = session.query(AuditLog).filter(AuditLog.action == "status_change", AuditLog.record_id == "HNX-FR-0001").first()
        assert audit is not None
        assert audit.actor_email == "coord@hnnoix.test"
        assert "Submitted" in audit.old_value
        assert "Cancelled" in audit.new_value
        assert audit.reason == "Applicant withdrew"
        assert audit.created_at is not None
    finally:
        session.close()
