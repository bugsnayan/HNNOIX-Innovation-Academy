"""
Database setup, schema creation, seed data, and helper queries for HNNOIX Innovation Academy.
Uses Python's built-in sqlite3 module with no ORM so the code stays beginner-friendly.
"""

import json
import os
import sqlite3
from datetime import datetime, timezone

# Default database file in the project root (can be overridden for tests)
DEFAULT_DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hnnoix.db")

# Mapping from category key to Registration ID prefix
CATEGORY_PREFIXES = {
    "junior": "HNX-JR",
    "college": "HNX-CS",
    "faculty": "HNX-FR",
    "professional": "HNX-IP",
}

# Seed rows for the programmes fee configuration table
SEED_PROGRAMMES = [
    ("Junior Inventor Initiative", "junior", "6-8", 9000, "3 months"),
    ("Junior Inventor Initiative", "junior", "9-12", 12000, "3 months"),
    ("Certified Inventor Fellowship", "college", "-", 18000, "3 months"),
    ("Certified Inventor Fellowship", "faculty", "-", 24000, "3 months"),
    ("Certified Inventor Fellowship", "professional", "-", 30000, "3 months"),
]


def get_db_path():
    """Return the active SQLite database path."""
    if os.environ.get("HNNOIX_DB_PATH"):
        return os.environ["HNNOIX_DB_PATH"]
    # On Vercel serverless functions, the project directory is read-only; /tmp is writable
    if os.environ.get("VERCEL"):
        return "/tmp/hnnoix.db"
    return DEFAULT_DB_PATH


def get_connection():
    """Open a SQLite connection with dictionary-like row access."""
    conn = sqlite3.connect(get_db_path(), timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def ensure_db():
    """Initialize and seed the database if the SQLite file does not exist yet."""
    if not os.path.exists(get_db_path()):
        init_db()


def init_db():
    """Create tables if needed and seed programmes + demo registrations."""
    conn = get_connection()
    try:
        cursor = conn.cursor()

        # 1. Programmes / Fee Configuration table
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS programmes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                programme TEXT NOT NULL,
                category TEXT NOT NULL,
                class_group TEXT NOT NULL,
                fee INTEGER NOT NULL,
                duration TEXT NOT NULL
            )
            """
        )

        # 2. Registrations table
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS registrations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                registration_id TEXT UNIQUE NOT NULL,
                category TEXT NOT NULL,
                programme TEXT NOT NULL,
                fee INTEGER NOT NULL,
                full_name TEXT NOT NULL,
                dob TEXT,
                age INTEGER,
                email TEXT NOT NULL,
                mobile TEXT NOT NULL,
                form_data TEXT NOT NULL,
                consent_version TEXT NOT NULL,
                consent_timestamp TEXT NOT NULL,
                payment_status TEXT NOT NULL,
                enrolment_status TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )

        # Seed programmes only if the table is empty
        cursor.execute("SELECT COUNT(*) FROM programmes")
        if cursor.fetchone()[0] == 0:
            cursor.executemany(
                """
                INSERT INTO programmes (programme, category, class_group, fee, duration)
                VALUES (?, ?, ?, ?, ?)
                """,
                SEED_PROGRAMMES,
            )

        # Seed 4 demo registrations (one per category) only if the table is empty
        cursor.execute("SELECT COUNT(*) FROM registrations")
        if cursor.fetchone()[0] == 0:
            seed_demo_registrations(cursor)

        conn.commit()
    finally:
        conn.close()


def seed_demo_registrations(cursor):
    """Insert 4 sample registrations (one for each category) for demonstration."""
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    samples = [
        {
            "registration_id": "HNX-JR-0001",
            "category": "junior",
            "programme": "Junior Inventor Initiative",
            "fee": 9000,
            "full_name": "Aarav Sharma",
            "dob": "2013-05-14",
            "age": 13,
            "email": "priya.sharma@example.com",
            "mobile": "9876543210",
            "form_data": {
                "student_full_name": "Aarav Sharma",
                "dob": "2013-05-14",
                "age": 13,
                "student_class": "8",
                "school_name": "Delhi Public School",
                "city": "Bengaluru",
                "state": "Karnataka",
                "country": "India",
                "parent_name": "Priya Sharma",
                "parent_email": "priya.sharma@example.com",
                "parent_mobile": "9876543210",
                "student_email": "aarav.s@example.com",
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
            "full_name": "Meera Nair",
            "dob": "2005-09-22",
            "age": 21,
            "email": "meera.nair@example.edu",
            "mobile": "9123456789",
            "form_data": {
                "full_name": "Meera Nair",
                "dob": "2005-09-22",
                "age": 21,
                "college_name": "National Institute of Technology",
                "course": "B.Tech",
                "branch": "Electronics and Communication",
                "year": "3",
                "city": "Kochi",
                "state": "Kerala",
                "email": "meera.nair@example.edu",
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
            "full_name": "Dr. Rajesh Kulkarni",
            "dob": None,
            "age": None,
            "email": "r.kulkarni@example.ac.in",
            "mobile": "9988776655",
            "form_data": {
                "full_name": "Dr. Rajesh Kulkarni",
                "institution": "Pune Institute of Computer Technology",
                "department": "Computer Engineering",
                "designation": "Associate Professor",
                "qualification": "Ph.D. in Computer Science",
                "research_areas": "Edge AI, Wireless Sensor Networks",
                "years_of_experience": 11,
                "email": "r.kulkarni@example.ac.in",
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
            "full_name": "Vikramaditya Rao",
            "dob": None,
            "age": None,
            "email": "vikram.rao@example.com",
            "mobile": "9001122334",
            "form_data": {
                "full_name": "Vikramaditya Rao",
                "organisation": "Bharat Telecom Systems",
                "designation": "Principal Systems Architect",
                "years_of_experience": 14,
                "domain_expertise": "5G Core Networks, Network Security",
                "email": "vikram.rao@example.com",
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
        cursor.execute(
            """
            INSERT INTO registrations (
                registration_id, category, programme, fee, full_name,
                dob, age, email, mobile, form_data,
                consent_version, consent_timestamp,
                payment_status, enrolment_status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                row["registration_id"],
                row["category"],
                row["programme"],
                row["fee"],
                row["full_name"],
                row["dob"],
                row["age"],
                row["email"],
                row["mobile"],
                json.dumps(row["form_data"]),
                row["consent_version"],
                row["consent_timestamp"],
                row["payment_status"],
                row["enrolment_status"],
                row["created_at"],
            ),
        )


def get_programme_config(category, student_class=None):
    """
    Read programme name, fee, and duration from the programmes table.
    Fee is never hardcoded in form handlers; it always comes from SQLite.
    """
    class_group = "-"
    if category == "junior":
        if str(student_class) in ("6", "7", "8"):
            class_group = "6-8"
        else:
            class_group = "9-12"

    conn = get_connection()
    try:
        row = conn.execute(
            """
            SELECT programme, category, class_group, fee, duration
            FROM programmes
            WHERE category = ? AND class_group = ?
            """,
            (category, class_group),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def get_junior_fee_map():
    """Return a dict mapping class_group ('6-8', '9-12') to programme details."""
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT programme, class_group, fee, duration FROM programmes WHERE category = 'junior'"
        ).fetchall()
        return {row["class_group"]: dict(row) for row in rows}
    finally:
        conn.close()


def generate_registration_id(conn, category):
    """
    Generate the next unique Registration ID for a category:
    HNX-JR-0001, HNX-CS-0001, HNX-FR-0001, or HNX-IP-0001.
    """
    prefix = CATEGORY_PREFIXES[category]
    rows = conn.execute(
        "SELECT registration_id FROM registrations WHERE registration_id LIKE ?",
        (f"{prefix}-%",),
    ).fetchall()

    max_num = 0
    for row in rows:
        parts = row["registration_id"].split("-")
        if len(parts) == 3 and parts[2].isdigit():
            max_num = max(max_num, int(parts[2]))

    return f"{prefix}-{max_num + 1:04d}"
