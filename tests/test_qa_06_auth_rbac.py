"""Area 6 QA Tests: Authentication, TOTP MFA, deny-by-default RBAC matrix, IDOR, and session security."""

import time
import pyotp
import pytest

from db import get_session
from models import StaffUser
from tests.conftest import login_staff


@pytest.mark.parametrize(
    "method,path",
    [
        ("GET", "/admin"),
        ("GET", "/admin/overview"),
        ("GET", "/admin/registrations/HNX-JR-0001"),
        ("GET", "/admin/finance"),
        ("GET", "/admin/batches"),
        ("GET", "/admin/programmes"),
        ("GET", "/admin/communications"),
        ("GET", "/admin/audit-logs"),
        ("GET", "/admin/staff"),
        ("GET", "/admin/export?scope=registrations&format=csv"),
        ("GET", "/admin/api/overview"),
        ("GET", "/admin/api/registrations"),
        ("GET", "/admin/api/registrations/HNX-JR-0001"),
        ("GET", "/admin/api/finance"),
        ("GET", "/admin/api/audit-logs"),
        ("POST", "/admin/api/registrations/HNX-JR-0001/status"),
    ],
)
def test_qa_6_1_unauthenticated_and_registrant_session_blocked(client, method, path):
    # 1. Unauthenticated -> 401
    r_anon = client.open(path, method=method)
    assert r_anon.status_code == 401

    # 2. Tampered session cookie -> 401
    client.set_cookie("session", "tampered.invalid.cookie")
    r_tamper = client.open(path, method=method)
    assert r_tamper.status_code == 401
    client.delete_cookie("session")

    # 3. Public registrant /track OTP session must NOT access /admin
    r_otp = client.post("/api/track/send-otp", json={"registration_id": "HNX-CS-0001"})
    code = r_otp.get_json()["sandbox_code"]
    assert client.post("/api/track/verify", json={"registration_id": "HNX-CS-0001", "code": code}).status_code == 200
    r_pub = client.open(path, method=method)
    assert r_pub.status_code == 401


@pytest.mark.parametrize(
    "email,endpoint,expected_status",
    [
        # Super Admin: full access
        ("super@hnnoix.test", "/admin/overview", 200),
        ("super@hnnoix.test", "/admin/api/registrations", 200),
        ("super@hnnoix.test", "/admin/finance", 200),
        ("super@hnnoix.test", "/admin/batches", 200),
        ("super@hnnoix.test", "/admin/programmes", 200),
        ("super@hnnoix.test", "/admin/communications", 200),
        ("super@hnnoix.test", "/admin/audit-logs", 200),
        ("super@hnnoix.test", "/admin/staff", 200),
        # Academy Admin: operations allowed, Finance/Audit/Staff denied
        ("academy@hnnoix.test", "/admin/overview", 200),
        ("academy@hnnoix.test", "/admin/api/registrations", 200),
        ("academy@hnnoix.test", "/admin/batches", 200),
        ("academy@hnnoix.test", "/admin/programmes", 200),
        ("academy@hnnoix.test", "/admin/communications", 200),
        ("academy@hnnoix.test", "/admin/finance", 403),
        ("academy@hnnoix.test", "/admin/audit-logs", 403),
        ("academy@hnnoix.test", "/admin/staff", 403),
        # Admissions Coordinator: registrations only, no Finance/Batches/Programmes/Exports/Audit
        ("coord@hnnoix.test", "/admin/api/registrations", 200),
        ("coord@hnnoix.test", "/admin/overview", 403),
        ("coord@hnnoix.test", "/admin/finance", 403),
        ("coord@hnnoix.test", "/admin/batches", 403),
        ("coord@hnnoix.test", "/admin/export?scope=registrations&format=csv", 403),
        ("coord@hnnoix.test", "/admin/audit-logs", 403),
        # Finance User: finance & finance export only, no registrations detail/batches/audit
        ("finance@hnnoix.test", "/admin/finance", 200),
        ("finance@hnnoix.test", "/admin/export?scope=finance&format=csv", 200),
        ("finance@hnnoix.test", "/admin/api/registrations", 403),
        ("finance@hnnoix.test", "/admin/registrations/HNX-JR-0001", 403),
        ("finance@hnnoix.test", "/admin/batches", 403),
        ("finance@hnnoix.test", "/admin/audit-logs", 403),
        # Management Viewer: aggregate overview only
        ("viewer@hnnoix.test", "/admin/overview", 200),
        ("viewer@hnnoix.test", "/admin/api/overview", 200),
        ("viewer@hnnoix.test", "/admin/api/registrations", 403),
        ("viewer@hnnoix.test", "/admin/finance", 403),
        ("viewer@hnnoix.test", "/admin/export?scope=registrations&format=csv", 403),
        ("viewer@hnnoix.test", "/admin/audit-logs", 403),
    ],
)
def test_qa_6_2_role_matrix_table_driven(client, email, endpoint, expected_status):
    login_staff(client, email)
    resp = client.get(endpoint)
    assert resp.status_code == expected_status


def test_qa_6_3_horizontal_idor_and_logout_invalidation(client):
    # Track HNX-CS-0001 then try accessing HNX-JR-0001 receipt
    r_otp = client.post("/api/track/send-otp", json={"registration_id": "HNX-CS-0001"})
    code = r_otp.get_json()["sandbox_code"]
    client.post("/api/track/verify", json={"registration_id": "HNX-CS-0001", "code": code})

    r_idor = client.get("/track/receipt/HNX-JR-0001")
    assert r_idor.status_code == 302  # Redirected back to /track without leaking HNX-JR-0001

    # Logout invalidates staff access
    login_staff(client, "coord@hnnoix.test")
    assert client.get("/admin").status_code == 200
    client.post("/admin/logout")
    assert client.get("/admin").status_code == 401


def test_qa_6_4_password_hashing_and_mfa_replay_protection(client):
    session = get_session()
    try:
        staff = session.query(StaffUser).filter(StaffUser.email == "super@hnnoix.test").first()
        assert not staff.password_hash.startswith("StrongPass")
        assert ":" in staff.password_hash  # scrypt/pbkdf2 format
        secret = staff.totp_secret
    finally:
        session.close()

    # Wrong MFA code rejected
    client.post("/admin/login", data={"email": "super@hnnoix.test", "password": "StrongPass!123"})
    r_bad_mfa = client.post("/admin/mfa", data={"code": "000000"})
    assert r_bad_mfa.status_code == 401

    # Valid MFA code works once
    valid_code = pyotp.TOTP(secret).now()
    r_ok = client.post("/admin/mfa", data={"code": valid_code})
    assert r_ok.status_code == 302
    client.post("/admin/logout")

    # Reusing the exact same TOTP code within same 30s window must be rejected (replay attack)
    client.post("/admin/login", data={"email": "super@hnnoix.test", "password": "StrongPass!123"})
    r_replay = client.post("/admin/mfa", data={"code": valid_code})
    assert r_replay.status_code == 401, "TOTP code replay within the same time step should be rejected"
