"""Phase 2 tests: public pages, multi-step fields, OTP, coupons, uploads, drafts, tracking, emails, and reminders."""

import io
from datetime import datetime, timedelta, timezone

from config import Config
from db import get_session
from models import EmailLog, Registration, RegistrationDocument


def _step2_common(**overrides):
    data = {
        "technology_interests": ["AI & Machine Learning", "IoT & Smart Systems"],
        "whatsapp_number": "9876543210",
        "preferred_batch_mode": "Weekend – Live Online",
        "referral_source": "LinkedIn",
        "terms_accepted": "on",
        "refund_policy_accepted": "on",
        "declaration_accepted": "on",
    }
    data.update(overrides)
    return data


def test_public_home_and_policy_pages_render(client):
    for path in ["/", "/privacy", "/terms", "/refund-policy", "/track"]:
        resp = client.get(path)
        assert resp.status_code == 200
    home = client.get("/").data.decode("utf-8")
    assert "Junior Inventor Initiative" in home
    assert "Certified Inventor Fellowship" in home
    assert "Frequently Asked Questions" in home


def test_junior_requires_parent_otp_and_logs_privacy_safe_email(client):
    payload = {
        "student_full_name": "Tara Student",
        "dob": "2012-09-01",
        "student_class": "8",
        "school_name": "Private High School",
        "city": "Bengaluru",
        "state": "Karnataka",
        "country": "India",
        "parent_name": "Anita Parent",
        "guardian_relationship": "Mother",
        "parent_email": "anita.parent@example.invalid",
        "parent_mobile": "9845012345",
        "emergency_contact": "9845012346",
        "parent_consent": "on",
        **_step2_common(whatsapp_number="9845012345"),
    }

    # Fails without parent mobile OTP verification
    r_no_otp = client.post("/register/junior", data=payload)
    assert r_no_otp.status_code == 400
    assert b"verify parent/guardian mobile number via OTP" in r_no_otp.data

    # Verify OTP
    r_send = client.post("/api/otp/send", json={"mobile": "9845012345"})
    code = r_send.get_json()["sandbox_code"]
    assert client.post("/api/otp/verify", json={"mobile": "9845012345", "code": code}).status_code == 200

    # Succeeds after OTP
    r_ok = client.post("/register/junior", data=payload)
    assert r_ok.status_code == 302
    assert "/payment/HNX-JR-0002" in r_ok.headers["Location"]

    # Email log contains no minor PII (no student name, DOB, or school)
    session = get_session()
    try:
        mail = (
            session.query(EmailLog)
            .filter(EmailLog.registration_id == "HNX-JR-0002")
            .first()
        )
        assert mail is not None
        assert "Tara Student" not in mail.body_preview
        assert "Private High School" not in mail.body_preview
        assert "2012-09-01" not in mail.body_preview
        assert "HNX-JR-0002" in mail.body_preview
    finally:
        session.close()


def test_college_id_upload_validation_and_storage(client, tmp_path, monkeypatch):
    monkeypatch.setattr(Config, "UPLOAD_FOLDER", str(tmp_path))

    # Reject spoofed PNG header
    bad_file = (io.BytesIO(b"not-a-real-png"), "idcard.png")
    r_bad = client.post(
        "/register/college",
        data={
            "full_name": "Arjun College",
            "dob": "2004-06-15",
            "college_name": "Demo Engg College",
            "enrolment_number": "EC2023009",
            "course": "B.Tech",
            "branch": "ECE",
            "year": "3",
            "expected_graduation_year": "2027",
            "city": "Chennai",
            "state": "Tamil Nadu",
            "email": "arjun@example.invalid",
            "mobile": "9840123456",
            "id_card_file": bad_file,
            **_step2_common(),
        },
        content_type="multipart/form-data",
    )
    assert r_bad.status_code == 400
    assert b"do not match the declared file type" in r_bad.data

    # Accept valid PNG magic bytes + coupon HNX10
    valid_png = (io.BytesIO(b"\x89PNG\r\n\x1a\n" + b"0" * 32), "idcard.png")
    r_ok = client.post(
        "/register/college",
        data={
            "full_name": "Arjun College",
            "dob": "2004-06-15",
            "college_name": "Demo Engg College",
            "enrolment_number": "EC2023009",
            "course": "B.Tech",
            "branch": "ECE",
            "year": "3",
            "expected_graduation_year": "2027",
            "city": "Chennai",
            "state": "Tamil Nadu",
            "email": "arjun@example.invalid",
            "mobile": "9840123456",
            "id_card_file": valid_png,
            **_step2_common(coupon_code="HNX10"),
        },
        content_type="multipart/form-data",
    )
    assert r_ok.status_code == 302
    assert "/payment/HNX-CS-0002" in r_ok.headers["Location"]

    session = get_session()
    try:
        reg = session.query(Registration).filter(Registration.registration_id == "HNX-CS-0002").first()
        assert reg.base_fee == 18000
        assert reg.discount_amount == 1800
        assert reg.fee == 16200
        doc = session.query(RegistrationDocument).filter(RegistrationDocument.registration_id == "HNX-CS-0002").first()
        assert doc is not None and doc.mime_type == "image/png"
    finally:
        session.close()


def test_faculty_requires_employee_id_for_personal_email(client):
    r_bad = client.post(
        "/register/faculty",
        data={
            "full_name": "Dr. Kavita Rao",
            "institution": "State University",
            "department": "Physics",
            "designation": "Assistant Professor",
            "qualification": "Ph.D.",
            "research_areas": "Quantum Optics",
            "years_of_experience": "7",
            "employee_id": "",
            "email": "kavita@gmail.com",
            "mobile": "9876543210",
            **_step2_common(),
        },
    )
    assert r_bad.status_code == 400
    assert b"Employee ID" in r_bad.data


def test_professional_employer_sponsoring_validates_gstin(client):
    r_bad = client.post(
        "/register/professional",
        data={
            "full_name": "Nikhil Pro",
            "organisation": "Tech Corp",
            "designation": "Lead",
            "industry_sector": "Telecom & Networking",
            "years_of_experience": "8",
            "domain_expertise": "5G",
            "employer_sponsoring": "on",
            "sponsor_company_name": "Tech Corp Pvt Ltd",
            "sponsor_gstin": "INVALIDGST",
            "sponsor_billing_contact": "billing@techcorp.invalid",
            "email": "nikhil@example.invalid",
            "mobile": "9876543210",
            **_step2_common(),
        },
    )
    assert r_bad.status_code == 400
    assert b"15-character GSTIN" in r_bad.data


def test_save_and_resume_draft_and_track_registration_receipt(client):
    # Save & resume draft
    r_draft = client.post(
        "/api/drafts/save",
        json={
            "category": "professional",
            "current_step": 2,
            "fields": {"full_name": "Draft User", "organisation": "Draft Org"},
        },
    )
    assert r_draft.status_code == 200
    token = r_draft.get_json()["draft_token"]

    r_resume = client.get(f"/register/professional?draft={token}")
    assert r_resume.status_code == 200
    assert b"Draft User" in r_resume.data

    # Track My Registration via OTP + receipt download for seeded Paid HNX-CS-0001
    r_otp = client.post("/api/track/send-otp", json={"registration_id": "HNX-CS-0001"})
    assert r_otp.status_code == 200
    code = r_otp.get_json()["sandbox_code"]

    r_verify = client.post(
        "/api/track/verify", json={"registration_id": "HNX-CS-0001", "code": code}
    )
    assert r_verify.status_code == 200

    r_track = client.get("/track?registration_id=HNX-CS-0001")
    assert r_track.status_code == 200 and b"View / Download Receipt" in r_track.data

    r_receipt = client.get("/track/receipt/HNX-CS-0001")
    assert r_receipt.status_code == 200 and b"RCPT-HNX-CS-0001" in r_receipt.data


def test_payment_reminders_cron_and_idempotency(client):
    # Unauthorized cron rejected
    assert client.post("/api/cron/payment-reminders").status_code == 401

    # Age pending registration HNX-FR-0001 by 25 hours -> triggers 1h & 24h reminders once
    session = get_session()
    try:
        reg = session.query(Registration).filter(Registration.registration_id == "HNX-FR-0001").first()
        reg.created_at = (datetime.now(timezone.utc) - timedelta(hours=25)).strftime("%Y-%m-%d %H:%M:%S")
        session.commit()
    finally:
        session.close()

    headers = {"Authorization": f"Bearer {Config.CRON_SECRET}"}
    r1 = client.post("/api/cron/payment-reminders", headers=headers)
    assert r1.status_code == 200
    sent_1 = r1.get_json()["items"]
    assert any(i["registration_id"] == "HNX-FR-0001" and i["milestone_hour"] == 1 for i in sent_1)
    assert any(i["registration_id"] == "HNX-FR-0001" and i["milestone_hour"] == 24 for i in sent_1)
    assert not any(i["registration_id"] == "HNX-FR-0001" and i["milestone_hour"] == 72 for i in sent_1)

    # Second run does not re-send already sent 1h / 24h reminders
    r2 = client.post("/api/cron/payment-reminders", headers=headers)
    assert r2.status_code == 200
    sent_2 = r2.get_json()["items"]
    assert not any(i["registration_id"] == "HNX-FR-0001" for i in sent_2)
