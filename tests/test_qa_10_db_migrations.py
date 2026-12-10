"""Area 10 QA Tests: Alembic drift, repeatability, DB-level constraints, and rollback atomicity."""

import os
import subprocess
import sys
import tempfile
import pytest
from sqlalchemy.exc import IntegrityError

from db import get_session
from models import Registration, StaffUser


def test_qa_10_1_alembic_upgrade_downgrade_reupgrade_and_drift_check():
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".db")
    db_path = tmp.name
    tmp.close()
    os.unlink(db_path)

    env = os.environ.copy()
    env["HNNOIX_DB_PATH"] = db_path
    env.pop("DATABASE_URL", None)

    alembic_exe = os.path.join(os.path.dirname(sys.executable), "alembic.exe")
    if not os.path.exists(alembic_exe):
        alembic_exe = "alembic"

    try:
        r1 = subprocess.run([alembic_exe, "upgrade", "head"], env=env, capture_output=True, text=True)
        assert r1.returncode == 0, r1.stderr
        r2 = subprocess.run([alembic_exe, "downgrade", "base"], env=env, capture_output=True, text=True)
        assert r2.returncode == 0, r2.stderr
        r3 = subprocess.run([alembic_exe, "upgrade", "head"], env=env, capture_output=True, text=True)
        assert r3.returncode == 0, r3.stderr
        r_check = subprocess.run([alembic_exe, "check"], env=env, capture_output=True, text=True)
        assert r_check.returncode == 0, f"Alembic drift detected:\n{r_check.stdout}\n{r_check.stderr}"
    finally:
        if os.path.exists(db_path):
            os.unlink(db_path)


def test_qa_10_2_db_unique_and_not_null_constraints_enforced(app_instance):
    session = get_session()
    try:
        # Duplicate registration_id rejected at DB level
        session.add(
            Registration(
                registration_id="HNX-JR-0001",
                category="junior",
                programme="Junior Inventor Initiative",
                fee=9000,
                full_name="Dup ID",
                email="dup@example.invalid",
                mobile="9876543210",
                form_data="{}",
                consent_version="v1.0",
                consent_timestamp="2026-12-09 10:00:00",
                payment_status="Payment Pending",
                enrolment_status="Submitted",
                created_at="2026-12-09 10:00:00",
            )
        )
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()

        # NOT NULL constraint on StaffUser.email
        session.add(StaffUser(email=None, full_name="No Email", role="Management Viewer", password_hash="x"))
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()
    finally:
        session.close()


def test_qa_10_3_transaction_rollback_leaves_no_orphan_rows(app_instance):
    session = get_session()
    try:
        before = session.query(Registration).count()
        session.add(
            Registration(
                registration_id="HNX-JR-9001",
                category="junior",
                programme="Junior Inventor Initiative",
                fee=9000,
                full_name="Rollback Test",
                email="rb@example.invalid",
                mobile="9876543210",
                form_data="{}",
                consent_version="v1.0",
                consent_timestamp="2026-12-09 10:00:00",
                payment_status="Payment Pending",
                enrolment_status="Submitted",
                created_at="2026-12-09 10:00:00",
            )
        )
        session.rollback()
        after = session.query(Registration).count()
        assert before == after
    finally:
        session.close()
