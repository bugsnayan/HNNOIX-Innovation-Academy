"""
Database engine, session management, schema initialization, seed data,
and race-safe Registration ID generation using SQLAlchemy (PostgreSQL + SQLite).
"""

import json
from datetime import datetime, timezone
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker
from werkzeug.security import generate_password_hash

from config import Config
from models import (
    Base,
    Batch,
    Coupon,
    EmailTemplate,
    PolicySetting,
    Programme,
    Registration,
    RegistrationSequence,
    StaffUser,
)

# Mapping from category key to Registration ID prefix
CATEGORY_PREFIXES = {
    "junior": "HNX-JR",
    "college": "HNX-CS",
    "faculty": "HNX-FR",
    "professional": "HNX-IP",
}

SEED_PROGRAMMES = [
    ("Junior Inventor Initiative", "junior", "6-8", 9000, "3 months"),
    ("Junior Inventor Initiative", "junior", "9-12", 12000, "3 months"),
    ("Certified Inventor Fellowship", "college", "-", 18000, "3 months"),
    ("Certified Inventor Fellowship", "faculty", "-", 24000, "3 months"),
    ("Certified Inventor Fellowship", "professional", "-", 30000, "3 months"),
]

_engine = None
_engine_url = None
_SessionFactory = None


def get_engine():
    """Return a cached SQLAlchemy engine, recreating it if DATABASE_URL/HNNOIX_DB_PATH changes."""
    global _engine, _engine_url, _SessionFactory
    url = Config.get_database_url()
    if _engine is None or _engine_url != url:
        if _engine is not None:
            _engine.dispose()
        connect_args = {}
        if url.startswith("sqlite:"):
            connect_args = {"check_same_thread": False, "timeout": 15}
        _engine = create_engine(url, pool_pre_ping=True, connect_args=connect_args)
        _engine_url = url
        _SessionFactory = sessionmaker(bind=_engine, autoflush=False, expire_on_commit=False)
    return _engine


def reset_engine():
    """Dispose the cached engine (used by tests when switching databases)."""
    global _engine, _engine_url, _SessionFactory
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _engine_url = None
    _SessionFactory = None


def get_session():
    """Create a new SQLAlchemy session."""
    get_engine()
    return _SessionFactory()


def ensure_db():
    """Ensure tables and baseline seed rows exist."""
    engine = get_engine()
    # Fast check: if programmes table is missing (fresh DB / fresh Vercel /tmp), initialize
    with engine.connect() as conn:
        exists = engine.dialect.has_table(conn, "registrations")
    if not exists:
        init_db()


def _upgrade_legacy_columns(engine):
    """Add new Phase 1 columns if upgrading an existing Phase 0 local SQLite DB."""
    inspector = inspect(engine)
    with engine.begin() as conn:
        if inspector.has_table("programmes"):
            prog_cols = {c["name"] for c in inspector.get_columns("programmes")}
            if "is_active" not in prog_cols:
                conn.execute(text("ALTER TABLE programmes ADD COLUMN is_active BOOLEAN NOT NULL DEFAULT 1"))
            if "created_at" not in prog_cols:
                conn.execute(text("ALTER TABLE programmes ADD COLUMN created_at DATETIME"))
                conn.execute(
                    text("UPDATE programmes SET created_at = :now WHERE created_at IS NULL"),
                    {"now": datetime.now(timezone.utc).isoformat()},
                )
            for col_name, ddl in [
                ("gst_rate", "ALTER TABLE programmes ADD COLUMN gst_rate FLOAT NOT NULL DEFAULT 18"),
                ("gst_treatment", "ALTER TABLE programmes ADD COLUMN gst_treatment VARCHAR(20) NOT NULL DEFAULT 'inclusive'"),
                ("effective_from", "ALTER TABLE programmes ADD COLUMN effective_from VARCHAR(20)"),
                ("version", "ALTER TABLE programmes ADD COLUMN version INTEGER NOT NULL DEFAULT 1"),
                ("updated_by_email", "ALTER TABLE programmes ADD COLUMN updated_by_email VARCHAR(180)"),
            ]:
                if col_name not in prog_cols:
                    conn.execute(text(ddl))
        if inspector.has_table("payment_orders"):
            po_cols = {c["name"] for c in inspector.get_columns("payment_orders")}
            if "reconciled" not in po_cols:
                conn.execute(text("ALTER TABLE payment_orders ADD COLUMN reconciled BOOLEAN NOT NULL DEFAULT 0"))
            if "settlement_status" not in po_cols:
                conn.execute(text("ALTER TABLE payment_orders ADD COLUMN settlement_status VARCHAR(30) NOT NULL DEFAULT 'Pending'"))
        if inspector.has_table("registrations"):
            reg_cols = {c["name"] for c in inspector.get_columns("registrations")}
            legacy_additions = [
                ("waiver_id", "ALTER TABLE registrations ADD COLUMN waiver_id INTEGER"),
                ("updated_at", "ALTER TABLE registrations ADD COLUMN updated_at VARCHAR(40)"),
                ("base_fee", "ALTER TABLE registrations ADD COLUMN base_fee INTEGER"),
                ("discount_amount", "ALTER TABLE registrations ADD COLUMN discount_amount INTEGER NOT NULL DEFAULT 0"),
                ("coupon_code", "ALTER TABLE registrations ADD COLUMN coupon_code VARCHAR(40)"),
                ("gst_rate", "ALTER TABLE registrations ADD COLUMN gst_rate FLOAT NOT NULL DEFAULT 18"),
                ("gst_amount", "ALTER TABLE registrations ADD COLUMN gst_amount INTEGER NOT NULL DEFAULT 0"),
                ("gst_treatment", "ALTER TABLE registrations ADD COLUMN gst_treatment VARCHAR(20) NOT NULL DEFAULT 'inclusive'"),
                ("refund_policy_accepted", "ALTER TABLE registrations ADD COLUMN refund_policy_accepted BOOLEAN NOT NULL DEFAULT 1"),
                ("receipt_number", "ALTER TABLE registrations ADD COLUMN receipt_number VARCHAR(40)"),
                ("batch_id", "ALTER TABLE registrations ADD COLUMN batch_id INTEGER"),
            ]
            for col_name, ddl in legacy_additions:
                if col_name not in reg_cols:
                    conn.execute(text(ddl))


def init_db():
    """Create all tables and seed programmes, sequences, demo registrations, and bootstrap admin."""
    engine = get_engine()
    Base.metadata.create_all(engine)
    _upgrade_legacy_columns(engine)

    session = get_session()
    try:
        # 1. Seed programmes if empty
        if session.query(Programme).count() == 0:
            for prog, cat, grp, fee, dur in SEED_PROGRAMMES:
                session.add(
                    Programme(
                        programme=prog,
                        category=cat,
                        class_group=grp,
                        fee=fee,
                        duration=dur,
                    )
                )

        # 2. Seed demo registrations if empty
        seeded_regs = False
        if session.query(Registration).count() == 0:
            _seed_demo_registrations(session)
            seeded_regs = True

        # 3. Ensure atomic sequence rows exist for all 4 categories
        for cat, prefix in CATEGORY_PREFIXES.items():
            seq = session.get(RegistrationSequence, cat)
            if seq is None:
                initial_num = 1 if seeded_regs else _max_existing_sequence(session, prefix)
                session.add(
                    RegistrationSequence(category=cat, prefix=prefix, last_number=initial_num)
                )

        # 4. Seed bootstrap Super Admin account if no staff users exist
        if session.query(StaffUser).count() == 0:
            session.add(
                StaffUser(
                    email=Config.BOOTSTRAP_ADMIN_EMAIL,
                    full_name="HNNOIX Super Admin",
                    role="Super Admin",
                    password_hash=generate_password_hash(Config.BOOTSTRAP_ADMIN_PASSWORD),
                    mfa_enabled=False,
                    is_active=True,
                )
            )

        # 5. Seed sample coupons if empty
        if session.query(Coupon).count() == 0:
            session.add_all(
                [
                    Coupon(
                        code="HNX10",
                        discount_type="percent",
                        discount_value=10,
                        applicable_category="all",
                        is_active=True,
                    ),
                    Coupon(
                        code="EARLY500",
                        discount_type="flat",
                        discount_value=500,
                        applicable_category="all",
                        is_active=True,
                    ),
                ]
            )

        # 6. Seed default batches if empty
        if session.query(Batch).count() == 0:
            session.add_all(
                [
                    Batch(
                        code="HNX-2026-JR-01",
                        name="Junior Inventor Cohort – Jan 2026",
                        programme="Junior Inventor Initiative",
                        category="junior",
                        mode="Weekend – Live Online",
                        start_date="2026-01-17",
                        end_date="2026-04-12",
                        capacity=30,
                        auto_promote_waitlist=True,
                    ),
                    Batch(
                        code="HNX-2026-FE-01",
                        name="Certified Inventor Fellowship – Jan 2026",
                        programme="Certified Inventor Fellowship",
                        category="all",
                        mode="Weekday Evening – Live Online",
                        start_date="2026-01-19",
                        end_date="2026-04-17",
                        capacity=40,
                        auto_promote_waitlist=False,
                    ),
                ]
            )

        # 7. Seed editable email templates if empty
        if session.query(EmailTemplate).count() == 0:
            session.add_all(
                [
                    EmailTemplate(
                        template_key="registration_received",
                        subject_template="HNNOIX Registration Received – {registration_id}",
                        body_intro="Your registration for {programme} has been recorded.",
                    ),
                    EmailTemplate(
                        template_key="payment_receipt",
                        subject_template="HNNOIX Payment Confirmed – {registration_id}",
                        body_intro="We have received your programme fee payment for {programme}.",
                    ),
                    EmailTemplate(
                        template_key="payment_reminder",
                        subject_template="Action Required: Complete Payment for {registration_id}",
                        body_intro="Your registration for {programme} is awaiting payment completion.",
                    ),
                ]
            )

        # 8. Seed versioned refund policy setting if empty
        if session.get(PolicySetting, "refund_policy_text") is None:
            session.add(
                PolicySetting(
                    key="refund_policy_text",
                    value=(
                        "Full refund (less gateway charges) up to 7 calendar days before cohort start; "
                        "50% refund within 7 days prior to start or during Week 1; no refunds after Week 1."
                    ),
                    version=1,
                )
            )

        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def _max_existing_sequence(session, prefix):
    rows = (
        session.query(Registration.registration_id)
        .filter(Registration.registration_id.like(f"{prefix}-%"))
        .all()
    )
    max_num = 0
    for (reg_id,) in rows:
        parts = reg_id.split("-")
        if len(parts) == 3 and parts[2].isdigit():
            max_num = max(max_num, int(parts[2]))
    return max_num


def _seed_demo_registrations(session):
    """Insert 4 clearly fictional sample registrations (one per category) for demo."""
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    samples = [
        {
            "registration_id": "HNX-JR-0001",
            "category": "junior",
            "programme": "Junior Inventor Initiative",
            "fee": 9000,
            "full_name": "Aarav Demo",
            "dob": "2013-05-14",
            "age": 13,
            "email": "guardian.demo@example.invalid",
            "mobile": "9876543210",
            "form_data": {
                "student_full_name": "Aarav Demo",
                "dob": "2013-05-14",
                "age": 13,
                "student_class": "8",
                "school_name": "Sample Public School",
                "city": "Bengaluru",
                "state": "Karnataka",
                "country": "India",
                "parent_name": "Priya Demo",
                "parent_email": "guardian.demo@example.invalid",
                "parent_mobile": "9876543210",
                "student_email": "aarav.demo@example.invalid",
                "technology_interests": ["AI & Machine Learning", "IoT & Smart Systems"],
                "parent_consent": True,
                "terms_accepted": True,
                "declaration_accepted": True,
                "duration": "3 months",
            },
            "consent_version": "v1.0",
            "consent_timestamp": now,
            "payment_status": "Paid",
            "enrolment_status": "Confirmed",
            "created_at": now,
        },
        {
            "registration_id": "HNX-CS-0001",
            "category": "college",
            "programme": "Certified Inventor Fellowship",
            "fee": 18000,
            "full_name": "Meera Sample",
            "dob": "2005-09-22",
            "age": 21,
            "email": "meera.sample@example.invalid",
            "mobile": "9123456789",
            "form_data": {
                "full_name": "Meera Sample",
                "dob": "2005-09-22",
                "age": 21,
                "college_name": "Demo Institute of Technology",
                "course": "B.Tech",
                "branch": "Electronics and Communication",
                "year": "3",
                "city": "Kochi",
                "state": "Kerala",
                "email": "meera.sample@example.invalid",
                "mobile": "9123456789",
                "technology_interests": ["Telecom & Wireless", "Computing & Electronics"],
                "terms_accepted": True,
                "declaration_accepted": True,
                "duration": "3 months",
            },
            "consent_version": "v1.0",
            "consent_timestamp": now,
            "payment_status": "Paid",
            "enrolment_status": "Under Verification",
            "created_at": now,
        },
        {
            "registration_id": "HNX-FR-0001",
            "category": "faculty",
            "programme": "Certified Inventor Fellowship",
            "fee": 24000,
            "full_name": "Dr. Rajesh Test",
            "dob": None,
            "age": None,
            "email": "r.test@example.invalid",
            "mobile": "9988776655",
            "form_data": {
                "full_name": "Dr. Rajesh Test",
                "institution": "Demo Engineering College",
                "department": "Computer Engineering",
                "designation": "Associate Professor",
                "qualification": "Ph.D. in Computer Science",
                "research_areas": "Edge AI, Wireless Sensor Networks",
                "years_of_experience": 11,
                "email": "r.test@example.invalid",
                "mobile": "9988776655",
                "terms_accepted": True,
                "declaration_accepted": True,
                "duration": "3 months",
            },
            "consent_version": "v1.0",
            "consent_timestamp": now,
            "payment_status": "Payment Pending",
            "enrolment_status": "Submitted",
            "created_at": now,
        },
        {
            "registration_id": "HNX-IP-0001",
            "category": "professional",
            "programme": "Certified Inventor Fellowship",
            "fee": 30000,
            "full_name": "Vikram Example",
            "dob": None,
            "age": None,
            "email": "vikram.example@example.invalid",
            "mobile": "9001122334",
            "form_data": {
                "full_name": "Vikram Example",
                "organisation": "Sample Telecom Systems",
                "designation": "Principal Systems Architect",
                "years_of_experience": 14,
                "domain_expertise": "5G Core Networks, Network Security",
                "email": "vikram.example@example.invalid",
                "mobile": "9001122334",
                "terms_accepted": True,
                "declaration_accepted": True,
                "duration": "3 months",
            },
            "consent_version": "v1.0",
            "consent_timestamp": now,
            "payment_status": "Payment Failed",
            "enrolment_status": "Submitted",
            "created_at": now,
        },
    ]

    for row in samples:
        session.add(
            Registration(
                registration_id=row["registration_id"],
                category=row["category"],
                programme=row["programme"],
                fee=row["fee"],
                full_name=row["full_name"],
                dob=row["dob"],
                age=row["age"],
                email=row["email"],
                mobile=row["mobile"],
                form_data=json.dumps(row["form_data"]),
                consent_version=row["consent_version"],
                consent_timestamp=row["consent_timestamp"],
                payment_status=row["payment_status"],
                enrolment_status=row["enrolment_status"],
                created_at=row["created_at"],
            )
        )


def get_programme_config(category, student_class=None):
    """Read programme name, fee, and duration from the programmes table."""
    class_group = "-"
    if category == "junior":
        class_group = "6-8" if str(student_class) in ("6", "7", "8") else "9-12"

    session = get_session()
    try:
        row = (
            session.query(Programme)
            .filter(
                Programme.category == category,
                Programme.class_group == class_group,
                Programme.is_active.is_(True),
            )
            .first()
        )
        if not row:
            return None
        return {
            "programme": row.programme,
            "category": row.category,
            "class_group": row.class_group,
            "fee": row.fee,
            "duration": row.duration,
        }
    finally:
        session.close()


def get_junior_fee_map():
    """Return a dict mapping class_group ('6-8', '9-12') to programme details."""
    session = get_session()
    try:
        rows = (
            session.query(Programme)
            .filter(Programme.category == "junior", Programme.is_active.is_(True))
            .all()
        )
        return {
            r.class_group: {
                "programme": r.programme,
                "class_group": r.class_group,
                "fee": r.fee,
                "duration": r.duration,
            }
            for r in rows
        }
    finally:
        session.close()


def generate_registration_id(session, category):
    """
    Race-safe Registration ID generator using an atomic sequence update inside
    the active database transaction (works on both PostgreSQL and SQLite).
    """
    # Ensure the sequence row exists if called directly in a fresh DB
    prefix = CATEGORY_PREFIXES[category]
    seq = session.get(RegistrationSequence, category)
    if seq is None:
        session.add(RegistrationSequence(category=category, prefix=prefix, last_number=0))
        session.flush()

    # Atomic increment acquires a row/write lock until transaction commit
    session.execute(
        text(
            "UPDATE registration_sequences SET last_number = last_number + 1 "
            "WHERE category = :category"
        ),
        {"category": category},
    )
    row = session.execute(
        text(
            "SELECT prefix, last_number FROM registration_sequences "
            "WHERE category = :category"
        ),
        {"category": category},
    ).fetchone()
    return f"{row.prefix}-{int(row.last_number):04d}"
