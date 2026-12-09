"""Unit & integration tests for Pydantic validation, fee snapshotting, and race-safe IDs."""

from concurrent.futures import ThreadPoolExecutor
from db import generate_registration_id, get_session
from models import Programme, Registration


def _verify_parent_otp(client, mobile: str):
    r1 = client.post("/api/otp/send", json={"mobile": mobile})
    assert r1.status_code == 200
    code = r1.get_json()["sandbox_code"]
    r2 = client.post("/api/otp/verify", json={"mobile": mobile, "code": code})
    assert r2.status_code == 200


def _base_step2():
    return {
        "technology_interests": ["AI & Machine Learning"],
        "whatsapp_number": "9876543210",
        "preferred_batch_mode": "Weekend – Live Online",
        "referral_source": "LinkedIn",
        "terms_accepted": "on",
        "refund_policy_accepted": "on",
        "declaration_accepted": "on",
    }


def test_rejects_non_indian_mobile(client):
    data = {
        "full_name": "Rohan Test",
        "organisation": "Acme Labs",
        "designation": "Engineer",
        "industry_sector": "AI, Data & Software",
        "years_of_experience": "5",
        "domain_expertise": "Cloud",
        "email": "rohan@example.invalid",
        "mobile": "1234567890",
        **_base_step2(),
    }
    resp = client.post("/register/professional", data=data)
    assert resp.status_code == 400
    assert b"valid 10-digit Indian mobile" in resp.data


def test_rejects_adult_dob_for_junior_class_6(client):
    _verify_parent_otp(client, "9876543210")
    data = {
        "student_full_name": "Adult In Class Six",
        "dob": "1995-05-10",
        "student_class": "6",
        "school_name": "Demo School",
        "city": "Pune",
        "state": "Maharashtra",
        "country": "India",
        "parent_name": "Parent Name",
        "guardian_relationship": "Mother",
        "parent_email": "parent@example.invalid",
        "parent_mobile": "9876543210",
        "emergency_contact": "9876543211",
        "parent_consent": "on",
        **_base_step2(),
    }
    resp = client.post("/register/junior", data=data)
    assert resp.status_code == 400
    assert b"inconsistent with Class 6" in resp.data


def test_rejects_child_dob_for_college(client):
    data = {
        "full_name": "Young Child",
        "dob": "2018-04-01",
        "college_name": "Demo College",
        "enrolment_number": "ENR2026001",
        "course": "B.Tech",
        "branch": "CSE",
        "year": "1",
        "expected_graduation_year": "2030",
        "city": "Kochi",
        "state": "Kerala",
        "email": "child@example.invalid",
        "mobile": "9876543210",
        **_base_step2(),
    }
    resp = client.post("/register/college", data=data)
    assert resp.status_code == 400
    assert b"inconsistent with College Student category" in resp.data


def test_fee_snapshot_preserved_when_programme_price_changes(client):
    _verify_parent_otp(client, "9876501234")
    data = {
        "student_full_name": "Kiran Patel",
        "dob": "2013-08-12",
        "student_class": "7",
        "school_name": "Sample High School",
        "city": "Ahmedabad",
        "state": "Gujarat",
        "country": "India",
        "parent_name": "Mina Patel",
        "guardian_relationship": "Mother",
        "parent_email": "mina@example.invalid",
        "parent_mobile": "9876501234",
        "emergency_contact": "9876501235",
        "parent_consent": "on",
        **_base_step2(),
        "whatsapp_number": "9876501234",
    }
    resp = client.post("/register/junior", data=data)
    assert resp.status_code == 302
    assert "/payment/HNX-JR-0002" in resp.headers["Location"]

    session = get_session()
    try:
        prog = (
            session.query(Programme)
            .filter(Programme.category == "junior", Programme.class_group == "6-8")
            .first()
        )
        prog.fee = 15000
        session.commit()

        saved = (
            session.query(Registration)
            .filter(Registration.registration_id == "HNX-JR-0002")
            .first()
        )
        assert saved.fee == 9000
        assert saved.base_fee == 9000
    finally:
        session.close()


def test_race_safe_registration_id_generation(app_instance):
    def create_id():
        s = get_session()
        try:
            rid = generate_registration_id(s, "college")
            s.commit()
            return rid
        finally:
            s.close()

    with ThreadPoolExecutor(max_workers=6) as pool:
        ids = list(pool.map(lambda _: create_id(), range(12)))

    assert len(ids) == 12
    assert len(set(ids)) == 12
