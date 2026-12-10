"""Area 8 QA Tests: Rate limiting, CAPTCHA enforcement, and duplicate detection."""

from config import Config
from db import get_session
from models import Registration
from tests.conftest import login_staff


def test_qa_8_1_rate_limits_on_registration_otp_and_payment_orders(client, monkeypatch):
    monkeypatch.setattr(Config, "RATE_LIMIT_ENABLED", True)
    monkeypatch.setattr(Config, "RATE_LIMIT_REGISTRATIONS_PER_HOUR", 2)
    monkeypatch.setattr(Config, "RATE_LIMIT_OTP_PER_HOUR", 2)
    monkeypatch.setattr(Config, "RATE_LIMIT_PAYMENT_ORDERS_PER_HOUR", 2)

    # Registration rate limit
    for _ in range(2):
        client.post("/register/professional", data={})
    r_reg_limit = client.post("/register/professional", data={})
    assert r_reg_limit.status_code == 429

    # OTP rate limit
    assert client.post("/api/otp/send", json={"mobile": "9876543210"}).status_code == 200
    assert client.post("/api/otp/send", json={"mobile": "9876543211"}).status_code == 200
    assert client.post("/api/otp/send", json={"mobile": "9876543212"}).status_code == 429

    # Payment order rate limit
    assert client.post("/api/payments/create-order", json={"registration_id": "HNX-FR-0001"}).status_code in (201, 400)
    assert client.post("/api/payments/create-order", json={"registration_id": "HNX-FR-0001"}).status_code in (201, 400)
    assert client.post("/api/payments/create-order", json={"registration_id": "HNX-FR-0001"}).status_code == 429


def test_qa_8_2_captcha_blocks_missing_token_when_enabled(client, monkeypatch):
    monkeypatch.setattr(Config, "CAPTCHA_ENABLED", True)
    monkeypatch.setattr(Config, "CAPTCHA_SECRET_KEY", "test-secret")
    resp = client.post("/register/professional", data={"full_name": "Bot Attempt"})
    assert resp.status_code == 400
    assert b"verification challenge" in resp.data


def test_qa_8_3_duplicate_detection_by_name_and_dob_flags_without_merging(client):
    """QA-8.3: Same name + DOB with DIFFERENT email and mobile should still flag duplicate."""
    session = get_session()
    try:
        session.add(
            Registration(
                registration_id="HNX-CS-0088",
                category="college",
                programme="Certified Inventor Fellowship",
                fee=18000,
                full_name="Meera Sample",
                dob="2005-09-22",
                age=21,
                email="other.meera@example.invalid",
                mobile="9999988888",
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
    r = client.get("/admin/registrations/HNX-CS-0088")
    assert r.status_code == 200
    assert b"Possible Duplicate Detected" in r.data
