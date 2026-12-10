"""Area 1 QA Tests: Registration Validation across all 4 categories."""

import pytest
from db import get_session
from models import Registration
from tests.conftest import login_staff


def _verify_otp(client, mobile):
    r1 = client.post("/api/otp/send", json={"mobile": mobile})
    code = r1.get_json()["sandbox_code"]
    assert client.post("/api/otp/verify", json={"mobile": mobile, "code": code}).status_code == 200


def _valid_payload(category):
    common = {
        "technology_interests": ["AI & Machine Learning", "IoT & Smart Systems"],
        "whatsapp_number": "9876543210",
        "preferred_batch_mode": "Weekend – Live Online",
        "referral_source": "LinkedIn",
        "terms_accepted": "on",
        "refund_policy_accepted": "on",
        "declaration_accepted": "on",
    }
    if category == "junior":
        return {
            "student_full_name": "Aarav Sharma",
            "dob": "2013-05-14",
            "student_class": "8",
            "school_name": "Kendriya Vidyalaya",
            "city": "Bengaluru",
            "state": "Karnataka",
            "country": "India",
            "parent_name": "Priya Sharma",
            "guardian_relationship": "Mother",
            "parent_email": "priya@example.invalid",
            "parent_mobile": "9876543210",
            "emergency_contact": "9876543211",
            "parent_consent": "on",
            **common,
        }
    if category == "college":
        return {
            "full_name": "Meera Nair",
            "dob": "2004-06-15",
            "college_name": "NIT Calicut",
            "enrolment_number": "B22001EC",
            "course": "B.Tech",
            "branch": "ECE",
            "year": "3",
            "expected_graduation_year": "2027",
            "city": "Kochi",
            "state": "Kerala",
            "email": "meera@example.invalid",
            "mobile": "9876543210",
            **common,
        }
    if category == "faculty":
        return {
            "full_name": "Dr. Rajesh Kulkarni",
            "institution": "COEP Pune",
            "department": "Computer Engineering",
            "designation": "Associate Professor",
            "qualification": "Ph.D.",
            "research_areas": "Edge AI",
            "years_of_experience": "10",
            "employee_id": "EMP-102",
            "email": "rajesh@coep.example.edu",
            "mobile": "9876543210",
            **common,
        }
    return {
        "full_name": "Vikram Rao",
        "organisation": "Bharat Telecom",
        "designation": "Principal Architect",
        "industry_sector": "Telecom & Networking",
        "years_of_experience": "12",
        "domain_expertise": "5G Core",
        "email": "vikram@example.invalid",
        "mobile": "9876543210",
        **common,
    }


@pytest.mark.parametrize(
    "category,prefix",
    [
        ("junior", "HNX-JR-"),
        ("college", "HNX-CS-"),
        ("faculty", "HNX-FR-"),
        ("professional", "HNX-IP-"),
    ],
)
def test_qa_1_1_valid_submission_all_categories(client, category, prefix):
    payload = _valid_payload(category)
    if category == "junior":
        _verify_otp(client, payload["parent_mobile"])
    resp = client.post(f"/register/{category}", data=payload)
    assert resp.status_code == 302
    assert f"/payment/{prefix}" in resp.headers["Location"]


@pytest.mark.parametrize(
    "missing_field",
    [
        "student_full_name",
        "dob",
        "student_class",
        "school_name",
        "city",
        "state",
        "country",
        "parent_name",
        "guardian_relationship",
        "parent_email",
        "parent_mobile",
        "emergency_contact",
        "whatsapp_number",
        "preferred_batch_mode",
        "referral_source",
        "parent_consent",
        "terms_accepted",
        "refund_policy_accepted",
        "declaration_accepted",
    ],
)
def test_qa_1_2_junior_missing_each_required_field(client, missing_field):
    payload = _valid_payload("junior")
    _verify_otp(client, payload["parent_mobile"])
    payload.pop(missing_field)
    resp = client.post("/register/junior", data=payload)
    assert resp.status_code == 400


@pytest.mark.parametrize(
    "bad_mobile",
    ["987654321", "98765432101", "98765abcde", "98765 43210", "+919876543210", "5876543210", "0876543210"],
)
def test_qa_1_3_invalid_indian_mobile_formats_rejected(client, bad_mobile):
    payload = _valid_payload("professional")
    payload["mobile"] = bad_mobile
    resp = client.post("/register/professional", data=payload)
    assert resp.status_code == 400


@pytest.mark.parametrize(
    "bad_email",
    ["missingat.com", "double..dots@example.com", ("a" * 290) + "@example.com"],
)
def test_qa_1_4_invalid_email_formats_rejected(client, bad_email):
    """QA-1.4: Double dots and excessively long emails (>180/254 chars) must be rejected."""
    payload = _valid_payload("professional")
    payload["email"] = bad_email
    resp = client.post("/register/professional", data=payload)
    assert resp.status_code == 400


@pytest.mark.parametrize(
    "bad_dob",
    ["2099-01-01", "2026-12-09", "1980-01-01", "not-a-date"],
)
def test_qa_1_5_invalid_dob_for_junior_class_6(client, bad_dob):
    payload = _valid_payload("junior")
    payload["student_class"] = "6"
    payload["dob"] = bad_dob
    _verify_otp(client, payload["parent_mobile"])
    resp = client.post("/register/junior", data=payload)
    assert resp.status_code == 400


@pytest.mark.parametrize("cls,expected_fee", [("6", 9000), ("7", 9000), ("8", 9000), ("9", 12000), ("10", 12000), ("11", 12000), ("12", 12000)])
def test_qa_1_6_junior_class_fee_mapping_and_invalid_class(client, cls, expected_fee):
    payload = _valid_payload("junior")
    payload["student_class"] = cls
    payload["dob"] = f"{2026 - (int(cls) + 5)}-05-01"
    _verify_otp(client, payload["parent_mobile"])
    resp = client.post("/register/junior", data=payload)
    assert resp.status_code == 302
    reg_id = resp.headers["Location"].split("/payment/")[-1]

    session = get_session()
    try:
        reg = session.query(Registration).filter(Registration.registration_id == reg_id).first()
        assert reg.fee == expected_fee
    finally:
        session.close()

    for bad_cls in ("5", "13", "abc"):
        bad_payload = _valid_payload("junior")
        bad_payload["student_class"] = bad_cls
        assert client.post("/register/junior", data=bad_payload).status_code == 400


def test_qa_1_7_unicode_trimming_long_strings_and_xss_escaping(client):
    payload = _valid_payload("professional")
    payload["full_name"] = "  आदित्य O'Connor <script>alert(1)</script>  "
    payload["organisation"] = "A" * 500
    resp = client.post("/register/professional", data=payload)
    assert resp.status_code == 302
    reg_id = resp.headers["Location"].split("/payment/")[-1]

    r_conf = client.get(f"/confirmation/{reg_id}")
    html = r_conf.data.decode("utf-8")
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html

    login_staff(client, "coord@hnnoix.test")
    r_admin = client.get("/admin")
    assert "<script>alert(1)</script>" not in r_admin.data.decode("utf-8")


def test_qa_1_8_mass_assignment_cannot_override_fee_status_or_id(client):
    payload = _valid_payload("professional")
    payload["fee"] = "1"
    payload["base_fee"] = "1"
    payload["payment_status"] = "Paid"
    payload["enrolment_status"] = "Confirmed"
    payload["registration_id"] = "HNX-IP-9999"

    resp = client.post("/register/professional", data=payload)
    assert resp.status_code == 302
    assert "HNX-IP-9999" not in resp.headers["Location"]
    reg_id = resp.headers["Location"].split("/payment/")[-1]

    session = get_session()
    try:
        reg = session.query(Registration).filter(Registration.registration_id == reg_id).first()
        assert reg.fee == 30000
        assert reg.payment_status == "Payment Pending"
        assert reg.enrolment_status == "Submitted"
    finally:
        session.close()
