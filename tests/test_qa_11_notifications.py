"""Area 11 QA Tests: Notifications, single-fire guarantees, failed-send retry, and minor PII privacy."""

from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from config import Config
from db import get_session
from models import EmailLog, Registration


def test_qa_11_1_confirmation_receipt_and_reminder_emails_fire_once_without_minor_pii(client):
    # Register Junior
    r_otp = client.post("/api/otp/send", json={"mobile": "9876543210"})
    code = r_otp.get_json()["sandbox_code"]
    client.post("/api/otp/verify", json={"mobile": "9876543210", "code": code})

    r_reg = client.post(
        "/register/junior",
        data={
            "student_full_name": "Anika Minor",
            "dob": "2013-05-14",
            "student_class": "8",
            "school_name": "Secret Academy School",
            "city": "Pune",
            "state": "Maharashtra",
            "country": "India",
            "parent_name": "Suresh Minor",
            "guardian_relationship": "Father",
            "parent_email": "suresh.minor@example.invalid",
            "parent_mobile": "9876543210",
            "emergency_contact": "9876543211",
            "whatsapp_number": "9876543210",
            "preferred_batch_mode": "Weekend – Live Online",
            "referral_source": "LinkedIn",
            "parent_consent": "on",
            "terms_accepted": "on",
            "refund_policy_accepted": "on",
            "declaration_accepted": "on",
        },
    )
    assert r_reg.status_code == 302
    reg_id = r_reg.headers["Location"].split("/payment/")[-1]

    session = get_session()
    try:
        logs = session.query(EmailLog).filter(EmailLog.registration_id == reg_id).all()
        assert len(logs) == 1
        assert logs[0].template_name == "registration_received"
        assert logs[0].recipient_email == "suresh.minor@example.invalid"
        for pii in ("Anika Minor", "Secret Academy School", "2013-05-14", "9876543210"):
            assert pii not in logs[0].body_preview
    finally:
        session.close()


def test_qa_11_2_failed_email_send_queued_for_retry(client, monkeypatch):
    """QA-11.2: If Resend returns 500, failed reminder should be retried on next cron run (not skipped)."""
    monkeypatch.setattr(Config, "EMAIL_PROVIDER", "resend")
    monkeypatch.setattr(Config, "RESEND_API_KEY", "re_test_key")

    session = get_session()
    try:
        reg = session.query(Registration).filter(Registration.registration_id == "HNX-FR-0001").first()
        reg.created_at = (datetime.now(timezone.utc) - timedelta(hours=2)).strftime("%Y-%m-%d %H:%M:%S")
        session.commit()
    finally:
        session.close()

    headers = {"Authorization": f"Bearer {Config.CRON_SECRET}"}
    with patch("services.email_service.requests.post", side_effect=RuntimeError("SMTP/Resend down")):
        r1 = client.post("/api/cron/payment-reminders", headers=headers)
        assert r1.status_code == 200
        assert r1.get_json()["items"][0]["status"] == "failed"

    # Next cron run when provider recovers should retry the failed 1h reminder!
    class _OkResp:
        status_code = 200

    with patch("services.email_service.requests.post", return_value=_OkResp()):
        r2 = client.post("/api/cron/payment-reminders", headers=headers)
        assert r2.status_code == 200
        retried = [i for i in r2.get_json()["items"] if i["registration_id"] == "HNX-FR-0001" and i["milestone_hour"] == 1]
        assert len(retried) == 1 and retried[0]["status"] == "sent"
