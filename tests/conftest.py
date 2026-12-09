"""Pytest fixtures for Phase 1 unit and integration tests."""

import os
import tempfile
import pyotp
import pytest
from werkzeug.security import generate_password_hash

from config import Config
from db import get_session, init_db, reset_engine
from models import StaffUser
from app import create_app


@pytest.fixture()
def app_instance(monkeypatch):
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".db")
    db_path = tmp.name
    tmp.close()

    monkeypatch.setenv("HNNOIX_DB_PATH", db_path)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("TESTING", "true")
    monkeypatch.setattr(Config, "RAZORPAY_KEY_ID", "rzp_test_key123")
    monkeypatch.setattr(Config, "RAZORPAY_KEY_SECRET", "rzp_test_secret_abc")
    monkeypatch.setattr(Config, "RAZORPAY_WEBHOOK_SECRET", "rzp_webhook_secret_xyz")
    monkeypatch.setattr(Config, "CAPTCHA_ENABLED", False)
    monkeypatch.setattr(Config, "RATE_LIMIT_ENABLED", False)

    reset_engine()
    application = create_app({"TESTING": True, "WTF_CSRF_ENABLED": False})
    init_db()

    # Seed one staff account per role with known passwords and TOTP secrets
    session = get_session()
    try:
        role_accounts = [
            ("super@hnnoix.test", "Super Admin", True),
            ("academy@hnnoix.test", "Academy Admin", True),
            ("coord@hnnoix.test", "Admissions Coordinator", False),
            ("finance@hnnoix.test", "Finance User", True),
            ("viewer@hnnoix.test", "Management Viewer", False),
        ]
        for email, role, mfa in role_accounts:
            existing = session.query(StaffUser).filter(StaffUser.email == email).first()
            if not existing:
                session.add(
                    StaffUser(
                        email=email,
                        full_name=f"Test {role}",
                        role=role,
                        password_hash=generate_password_hash("StrongPass!123"),
                        totp_secret=pyotp.random_base32() if mfa else None,
                        mfa_enabled=mfa,
                        is_active=True,
                    )
                )
        session.commit()
    finally:
        session.close()

    yield application

    reset_engine()
    if os.path.exists(db_path):
        os.unlink(db_path)


@pytest.fixture()
def client(app_instance):
    return app_instance.test_client()


def login_staff(client, email: str, password: str = "StrongPass!123"):
    """Helper to sign in a staff user (completing TOTP MFA if enabled)."""
    resp = client.post("/admin/login", data={"email": email, "password": password})
    if resp.status_code == 302 and "/admin/mfa" in resp.headers.get("Location", ""):
        session = get_session()
        try:
            staff = session.query(StaffUser).filter(StaffUser.email == email).first()
            code = pyotp.TOTP(staff.totp_secret).now()
        finally:
            session.close()
        resp = client.post("/admin/mfa", data={"code": code})
    return resp
