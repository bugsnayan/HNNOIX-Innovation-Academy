"""Integration tests for admin authentication, TOTP MFA, deny-by-default RBAC, rate limiting, and audit logs."""

from config import Config
from db import get_session
from models import AuditLog, Registration
from tests.conftest import login_staff


def test_unauthenticated_admin_routes_return_401(client):
    assert client.get("/admin").status_code == 401
    assert client.get("/admin/overview").status_code == 401
    assert client.get("/admin/finance").status_code == 401
    assert client.get("/admin/audit-logs").status_code == 401
    assert client.get("/admin/api/registrations").status_code == 401
    assert client.get("/admin/api/finance").status_code == 401
    assert client.get("/admin/api/audit-logs").status_code == 401


def test_privileged_role_requires_mfa_before_admin_access(client):
    # Password login redirects to MFA, and /admin remains 401 until TOTP verified
    resp = client.post("/admin/login", data={"email": "super@hnnoix.test", "password": "StrongPass!123"})
    assert resp.status_code == 302
    assert "/admin/mfa" in resp.headers["Location"]
    assert client.get("/admin").status_code == 401

    # Complete login with TOTP
    login_staff(client, "super@hnnoix.test")
    assert client.get("/admin").status_code == 200


def test_coordinator_denied_finance_and_audit_and_gateway_fields(client):
    login_staff(client, "coord@hnnoix.test")
    assert client.get("/admin").status_code == 200
    assert client.get("/admin/finance").status_code == 403
    assert client.get("/admin/api/finance").status_code == 403
    assert client.get("/admin/audit-logs").status_code == 403
    assert client.get("/admin/staff").status_code == 403

    # Detail view succeeds and logs minor_record_view, without gateway internals
    r_detail = client.get("/admin/api/registrations/HNX-JR-0001")
    assert r_detail.status_code == 200
    payload = r_detail.get_json()
    assert "payment_orders" not in payload

    session = get_session()
    try:
        view_log = (
            session.query(AuditLog)
            .filter(
                AuditLog.action == "minor_record_view",
                AuditLog.record_id == "HNX-JR-0001",
                AuditLog.actor_email == "coord@hnnoix.test",
            )
            .first()
        )
        assert view_log is not None
    finally:
        session.close()


def test_finance_user_sees_redacted_minor_profiles_and_can_record_waiver(client):
    login_staff(client, "finance@hnnoix.test")
    assert client.get("/admin/finance").status_code == 200
    assert client.get("/admin/registrations/HNX-JR-0001").status_code == 403
    assert client.get("/admin/audit-logs").status_code == 403

    r_fin = client.get("/admin/api/finance")
    assert r_fin.status_code == 200
    junior_rows = [r for r in r_fin.get_json() if r["registration_id"] == "HNX-JR-0001"]
    assert junior_rows[0]["full_name"] == "[Minor – Masked for Finance]"
    assert junior_rows[0]["dob"] == "[Redacted]"

    # Record waiver for pending HNX-FR-0001
    r_waiver = client.post(
        "/admin/finance/waiver/HNX-FR-0001",
        data={
            "waiver_type": "Scholarship",
            "reference_code": "SCH-2026-01",
            "reason": "100% merit fellowship grant approved",
        },
    )
    assert r_waiver.status_code == 302

    # Now coordinator can confirm HNX-FR-0001 because waiver is recorded
    client.post("/admin/logout")
    login_staff(client, "coord@hnnoix.test")
    r_status = client.post(
        "/admin/api/registrations/HNX-FR-0001/status",
        json={"enrolment_status": "Confirmed", "reason": "Waiver verified"},
    )
    assert r_status.status_code == 200


def test_management_viewer_sees_aggregate_only(client):
    login_staff(client, "viewer@hnnoix.test")
    assert client.get("/admin/overview").status_code == 200
    assert client.get("/admin/api/overview").status_code == 200
    assert client.get("/admin/api/registrations").status_code == 403
    assert client.get("/admin/registrations/HNX-JR-0001").status_code == 403
    assert client.get("/admin/finance").status_code == 403
    assert client.get("/admin/audit-logs").status_code == 403


def test_coordinator_cannot_confirm_unpaid_registration(client):
    login_staff(client, "coord@hnnoix.test")
    resp = client.post(
        "/admin/api/registrations/HNX-FR-0001/status",
        json={"enrolment_status": "Confirmed", "reason": "Trying to bypass payment"},
    )
    assert resp.status_code == 400
    assert "Confirmed" in resp.get_json()["error"]


def test_rate_limiting_blocks_excess_login_attempts(client, monkeypatch):
    monkeypatch.setattr(Config, "RATE_LIMIT_ENABLED", True)
    monkeypatch.setattr(Config, "RATE_LIMIT_LOGINS_PER_15M", 2)

    client.post("/admin/login", data={"email": "x@hnnoix.test", "password": "wrong"})
    client.post("/admin/login", data={"email": "x@hnnoix.test", "password": "wrong"})
    r3 = client.post("/admin/login", data={"email": "x@hnnoix.test", "password": "wrong"})
    assert r3.status_code == 429
