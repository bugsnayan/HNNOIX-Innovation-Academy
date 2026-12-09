"""
HNNOIX Innovation Academy – Inventor Registration (Beginner Prototype)
Flask application serving category selection, registration forms, mock payment,
confirmation, and a simple admin dashboard backed by SQLite.
"""

import json
import re
from datetime import date, datetime, timezone
from flask import Flask, abort, redirect, render_template, request, url_for

from db import (
    ensure_db,
    generate_registration_id,
    get_connection,
    get_junior_fee_map,
    get_programme_config,
    init_db,
)

app = Flask(__name__)


@app.before_request
def check_db_exists():
    """Ensure SQLite tables and seed data exist (handles fresh /tmp on serverless hosts)."""
    ensure_db()

# Valid statuses used across payment, confirmation, and admin views
PAYMENT_STATUSES = ["Payment Pending", "Payment Failed", "Paid"]
ENROLMENT_STATUSES = [
    "Submitted",
    "Under Verification",
    "Confirmed",
    "Waitlisted",
    "Cancelled",
]

# Category display metadata
CATEGORIES = {
    "junior": {
        "key": "junior",
        "title": "Junior Inventor",
        "description": "School students, Class 6–12",
        "programme": "Junior Inventor Initiative",
        "duration": "3 months",
    },
    "college": {
        "key": "college",
        "title": "College Student",
        "description": "Undergraduate and postgraduate college students",
        "programme": "Certified Inventor Fellowship",
        "duration": "3 months",
    },
    "faculty": {
        "key": "faculty",
        "title": "Faculty / Researcher",
        "description": "Academic faculty members and research scholars",
        "programme": "Certified Inventor Fellowship",
        "duration": "3 months",
    },
    "professional": {
        "key": "professional",
        "title": "Industry Professional",
        "description": "Working professionals and domain experts",
        "programme": "Certified Inventor Fellowship",
        "duration": "3 months",
    },
}

# Shared technology interest options for Junior and College forms
TECH_INTERESTS = [
    "AI & Machine Learning",
    "Telecom & Wireless",
    "IoT & Smart Systems",
    "Computing & Electronics",
    "Software & Digital Technologies",
    "Networking & Cybersecurity",
    "Other",
]

EMAIL_REGEX = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
MOBILE_REGEX = re.compile(r"^\d{10}$")


# ---------------------------------------------------------------------------
# Helper functions for validation and formatting
# ---------------------------------------------------------------------------

def calculate_age_from_dob(dob_str):
    """Parse YYYY-MM-DD date string and return (age_int, error_message)."""
    if not dob_str:
        return None, "Date of birth is required."
    try:
        dob_date = datetime.strptime(dob_str, "%Y-%m-%d").date()
    except ValueError:
        return None, "Please enter a valid date of birth."

    today = date.today()
    if dob_date >= today:
        return None, "Date of birth must be in the past."

    age = today.year - dob_date.year - (
        (today.month, today.day) < (dob_date.month, dob_date.day)
    )
    if age < 5 or age > 100:
        return None, "Please enter a valid date of birth."
    return age, None


def validate_required_text(value, label, min_len=1):
    """Trim whitespace and ensure a required text field meets minimum length."""
    cleaned = (value or "").strip()
    if not cleaned:
        return "", f"{label} is required."
    if len(cleaned) < min_len:
        return cleaned, f"{label} must be at least {min_len} characters."
    return cleaned, None


def validate_email(value, label="Email", required=True):
    """Validate email format."""
    cleaned = (value or "").strip()
    if not cleaned:
        return ("", f"{label} is required.") if required else ("", None)
    if not EMAIL_REGEX.match(cleaned):
        return cleaned, f"Please enter a valid {label.lower()}."
    return cleaned, None


def validate_mobile(value, label="Mobile number"):
    """Validate that mobile number contains exactly 10 digits."""
    cleaned = (value or "").strip()
    if not cleaned:
        return "", f"{label} is required."
    if not MOBILE_REGEX.match(cleaned):
        return cleaned, f"{label} must be exactly 10 digits."
    return cleaned, None


def validate_experience(value):
    """Validate non-negative numeric years of experience."""
    cleaned = (value or "").strip()
    if cleaned == "":
        return None, "Years of experience is required."
    try:
        years = float(cleaned)
    except ValueError:
        return cleaned, "Years of experience must be a valid number."
    if years < 0 or years > 70:
        return cleaned, "Years of experience must be between 0 and 70."
    # Store integer if whole number (e.g. 5 instead of 5.0)
    return int(years) if years.is_integer() else years, None


def validate_registration_form(category, form):
    """
    Validate submitted form fields on the server side for the given category.
    Returns (normalized_record_dict, errors_dict).
    """
    errors = {}
    values = {}
    form_data = {}

    if category == "junior":
        student_name, err = validate_required_text(
            form.get("student_full_name"), "Student full name", min_len=2
        )
        if err:
            errors["student_full_name"] = err
        values["student_full_name"] = student_name

        dob_raw = (form.get("dob") or "").strip()
        age, err = calculate_age_from_dob(dob_raw)
        if err:
            errors["dob"] = err
        values["dob"] = dob_raw

        student_class = (form.get("student_class") or "").strip()
        if student_class not in ("6", "7", "8", "9", "10", "11", "12"):
            errors["student_class"] = "Please select a class (6 to 12)."
        values["student_class"] = student_class

        school_name, err = validate_required_text(form.get("school_name"), "School name")
        if err:
            errors["school_name"] = err
        values["school_name"] = school_name

        city, err = validate_required_text(form.get("city"), "City")
        if err:
            errors["city"] = err
        values["city"] = city

        state, err = validate_required_text(form.get("state"), "State")
        if err:
            errors["state"] = err
        values["state"] = state

        country, err = validate_required_text(form.get("country"), "Country")
        if err:
            errors["country"] = err
        values["country"] = country

        parent_name, err = validate_required_text(
            form.get("parent_name"), "Parent/guardian name"
        )
        if err:
            errors["parent_name"] = err
        values["parent_name"] = parent_name

        parent_email, err = validate_email(
            form.get("parent_email"), label="Parent/guardian email", required=True
        )
        if err:
            errors["parent_email"] = err
        values["parent_email"] = parent_email

        parent_mobile, err = validate_mobile(
            form.get("parent_mobile"), label="Parent/guardian mobile"
        )
        if err:
            errors["parent_mobile"] = err
        values["parent_mobile"] = parent_mobile

        student_email, err = validate_email(
            form.get("student_email"), label="Student email", required=False
        )
        if err:
            errors["student_email"] = err
        values["student_email"] = student_email

        selected_interests = [
            item for item in form.getlist("technology_interests") if item in TECH_INTERESTS
        ]
        values["technology_interests"] = selected_interests

        parent_consent = form.get("parent_consent") == "on"
        if not parent_consent:
            errors["parent_consent"] = "Parent/guardian consent is required."
        values["parent_consent"] = parent_consent

        terms_accepted = form.get("terms_accepted") == "on"
        if not terms_accepted:
            errors["terms_accepted"] = "You must acknowledge the Terms and Privacy Policy."
        values["terms_accepted"] = terms_accepted

        declaration_accepted = form.get("declaration_accepted") == "on"
        if not declaration_accepted:
            errors["declaration_accepted"] = "You must accept the declaration."
        values["declaration_accepted"] = declaration_accepted

        form_data = {
            "student_full_name": student_name,
            "dob": dob_raw,
            "age": age,
            "student_class": student_class,
            "school_name": school_name,
            "city": city,
            "state": state,
            "country": country,
            "parent_name": parent_name,
            "parent_email": parent_email,
            "parent_mobile": parent_mobile,
            "student_email": student_email,
            "technology_interests": selected_interests,
            "parent_consent": parent_consent,
            "terms_accepted": terms_accepted,
            "declaration_accepted": declaration_accepted,
        }
        record = {
            "full_name": student_name,
            "dob": dob_raw,
            "age": age,
            "email": parent_email,
            "mobile": parent_mobile,
            "student_class": student_class,
            "form_data": form_data,
        }
        return record, values, errors

    if category == "college":
        full_name, err = validate_required_text(
            form.get("full_name"), "Full name", min_len=2
        )
        if err:
            errors["full_name"] = err
        values["full_name"] = full_name

        dob_raw = (form.get("dob") or "").strip()
        age, err = calculate_age_from_dob(dob_raw)
        if err:
            errors["dob"] = err
        values["dob"] = dob_raw

        college_name, err = validate_required_text(
            form.get("college_name"), "College/University name"
        )
        if err:
            errors["college_name"] = err
        values["college_name"] = college_name

        course, err = validate_required_text(form.get("course"), "Course")
        if err:
            errors["course"] = err
        values["course"] = course

        branch, err = validate_required_text(form.get("branch"), "Branch")
        if err:
            errors["branch"] = err
        values["branch"] = branch

        year = (form.get("year") or "").strip()
        if year not in ("1", "2", "3", "4", "5"):
            errors["year"] = "Please select a year (1 to 5)."
        values["year"] = year

        city, err = validate_required_text(form.get("city"), "City")
        if err:
            errors["city"] = err
        values["city"] = city

        state, err = validate_required_text(form.get("state"), "State")
        if err:
            errors["state"] = err
        values["state"] = state

        email, err = validate_email(form.get("email"), label="Email", required=True)
        if err:
            errors["email"] = err
        values["email"] = email

        mobile, err = validate_mobile(form.get("mobile"), label="Mobile")
        if err:
            errors["mobile"] = err
        values["mobile"] = mobile

        selected_interests = [
            item for item in form.getlist("technology_interests") if item in TECH_INTERESTS
        ]
        values["technology_interests"] = selected_interests

        terms_accepted = form.get("terms_accepted") == "on"
        if not terms_accepted:
            errors["terms_accepted"] = "You must acknowledge the Terms and Privacy Policy."
        values["terms_accepted"] = terms_accepted

        declaration_accepted = form.get("declaration_accepted") == "on"
        if not declaration_accepted:
            errors["declaration_accepted"] = "You must accept the declaration."
        values["declaration_accepted"] = declaration_accepted

        form_data = {
            "full_name": full_name,
            "dob": dob_raw,
            "age": age,
            "college_name": college_name,
            "course": course,
            "branch": branch,
            "year": year,
            "city": city,
            "state": state,
            "email": email,
            "mobile": mobile,
            "technology_interests": selected_interests,
            "terms_accepted": terms_accepted,
            "declaration_accepted": declaration_accepted,
        }
        record = {
            "full_name": full_name,
            "dob": dob_raw,
            "age": age,
            "email": email,
            "mobile": mobile,
            "student_class": None,
            "form_data": form_data,
        }
        return record, values, errors

    if category == "faculty":
        full_name, err = validate_required_text(
            form.get("full_name"), "Full name", min_len=2
        )
        if err:
            errors["full_name"] = err
        values["full_name"] = full_name

        institution, err = validate_required_text(form.get("institution"), "Institution")
        if err:
            errors["institution"] = err
        values["institution"] = institution

        department, err = validate_required_text(form.get("department"), "Department")
        if err:
            errors["department"] = err
        values["department"] = department

        designation, err = validate_required_text(form.get("designation"), "Designation")
        if err:
            errors["designation"] = err
        values["designation"] = designation

        qualification, err = validate_required_text(
            form.get("qualification"), "Qualification"
        )
        if err:
            errors["qualification"] = err
        values["qualification"] = qualification

        research_areas, err = validate_required_text(
            form.get("research_areas"), "Research areas"
        )
        if err:
            errors["research_areas"] = err
        values["research_areas"] = research_areas

        experience, err = validate_experience(form.get("years_of_experience"))
        if err:
            errors["years_of_experience"] = err
        values["years_of_experience"] = (form.get("years_of_experience") or "").strip()

        email, err = validate_email(form.get("email"), label="Email", required=True)
        if err:
            errors["email"] = err
        values["email"] = email

        mobile, err = validate_mobile(form.get("mobile"), label="Mobile")
        if err:
            errors["mobile"] = err
        values["mobile"] = mobile

        terms_accepted = form.get("terms_accepted") == "on"
        if not terms_accepted:
            errors["terms_accepted"] = "You must acknowledge the Terms and Privacy Policy."
        values["terms_accepted"] = terms_accepted

        declaration_accepted = form.get("declaration_accepted") == "on"
        if not declaration_accepted:
            errors["declaration_accepted"] = "You must accept the declaration."
        values["declaration_accepted"] = declaration_accepted

        form_data = {
            "full_name": full_name,
            "institution": institution,
            "department": department,
            "designation": designation,
            "qualification": qualification,
            "research_areas": research_areas,
            "years_of_experience": experience,
            "email": email,
            "mobile": mobile,
            "terms_accepted": terms_accepted,
            "declaration_accepted": declaration_accepted,
        }
        record = {
            "full_name": full_name,
            "dob": None,
            "age": None,
            "email": email,
            "mobile": mobile,
            "student_class": None,
            "form_data": form_data,
        }
        return record, values, errors

    # category == "professional"
    full_name, err = validate_required_text(
        form.get("full_name"), "Full name", min_len=2
    )
    if err:
        errors["full_name"] = err
    values["full_name"] = full_name

    organisation, err = validate_required_text(form.get("organisation"), "Organisation")
    if err:
        errors["organisation"] = err
    values["organisation"] = organisation

    designation, err = validate_required_text(form.get("designation"), "Designation")
    if err:
        errors["designation"] = err
    values["designation"] = designation

    experience, err = validate_experience(form.get("years_of_experience"))
    if err:
        errors["years_of_experience"] = err
    values["years_of_experience"] = (form.get("years_of_experience") or "").strip()

    domain_expertise, err = validate_required_text(
        form.get("domain_expertise"), "Domain expertise"
    )
    if err:
        errors["domain_expertise"] = err
    values["domain_expertise"] = domain_expertise

    email, err = validate_email(form.get("email"), label="Email", required=True)
    if err:
        errors["email"] = err
    values["email"] = email

    mobile, err = validate_mobile(form.get("mobile"), label="Mobile")
    if err:
        errors["mobile"] = err
    values["mobile"] = mobile

    terms_accepted = form.get("terms_accepted") == "on"
    if not terms_accepted:
        errors["terms_accepted"] = "You must acknowledge the Terms and Privacy Policy."
    values["terms_accepted"] = terms_accepted

    declaration_accepted = form.get("declaration_accepted") == "on"
    if not declaration_accepted:
        errors["declaration_accepted"] = "You must accept the declaration."
    values["declaration_accepted"] = declaration_accepted

    form_data = {
        "full_name": full_name,
        "organisation": organisation,
        "designation": designation,
        "years_of_experience": experience,
        "domain_expertise": domain_expertise,
        "email": email,
        "mobile": mobile,
        "terms_accepted": terms_accepted,
        "declaration_accepted": declaration_accepted,
    }
    record = {
        "full_name": full_name,
        "dob": None,
        "age": None,
        "email": email,
        "mobile": mobile,
        "student_class": None,
        "form_data": form_data,
    }
    return record, values, errors


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    """Step 1: Home / Category Selection page with 4 category cards."""
    conn = get_connection()
    try:
        rows = conn.execute("SELECT * FROM programmes ORDER BY id").fetchall()
    finally:
        conn.close()

    # Build fee display per category from the database programmes table
    fee_labels = {}
    junior_fees = []
    for row in rows:
        cat = row["category"]
        if cat == "junior":
            junior_fees.append(f"Class {row['class_group']}: ₹{row['fee']:,}")
        else:
            fee_labels[cat] = f"₹{row['fee']:,}"
    fee_labels["junior"] = " / ".join(junior_fees)

    return render_template("index.html", categories=CATEGORIES, fee_labels=fee_labels)


@app.route("/register/<category>", methods=["GET", "POST"])
def register(category):
    """Step 2: Category-specific registration form and server-side submission."""
    if category not in CATEGORIES:
        abort(404)

    category_info = CATEGORIES[category]
    junior_fee_map = get_junior_fee_map() if category == "junior" else {}
    programme_config = (
        None if category == "junior" else get_programme_config(category)
    )

    if request.method == "GET":
        default_values = {"country": "India"} if category == "junior" else {}
        return render_template(
            "register.html",
            category=category,
            category_info=category_info,
            programme_config=programme_config,
            junior_fee_map=junior_fee_map,
            tech_interests=TECH_INTERESTS,
            values=default_values,
            errors={},
        )

    # POST: validate submitted form on the server
    record, values, errors = validate_registration_form(category, request.form)

    if errors:
        return (
            render_template(
                "register.html",
                category=category,
                category_info=category_info,
                programme_config=programme_config,
                junior_fee_map=junior_fee_map,
                tech_interests=TECH_INTERESTS,
                values=values,
                errors=errors,
            ),
            400,
        )

    # Always read programme and fee from the programmes table at registration time
    selected_programme = get_programme_config(category, record["student_class"])
    if not selected_programme:
        abort(500, description="Programme configuration not found in database.")

    record["form_data"]["duration"] = selected_programme["duration"]

    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    consent_version = "v1.0"

    conn = get_connection()
    try:
        registration_id = generate_registration_id(conn, category)
        conn.execute(
            """
            INSERT INTO registrations (
                registration_id, category, programme, fee, full_name,
                dob, age, email, mobile, form_data,
                consent_version, consent_timestamp,
                payment_status, enrolment_status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                registration_id,
                category,
                selected_programme["programme"],
                selected_programme["fee"],
                record["full_name"],
                record["dob"],
                record["age"],
                record["email"],
                record["mobile"],
                json.dumps(record["form_data"]),
                consent_version,
                now_utc,
                "Payment Pending",
                "Submitted",
                now_utc,
            ),
        )
        conn.commit()
    finally:
        conn.close()

    return redirect(url_for("payment", registration_id=registration_id))


@app.route("/payment/<registration_id>", methods=["GET", "POST"])
def payment(registration_id):
    """Step 6: Mock Payment page (no real payment gateway)."""
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM registrations WHERE registration_id = ?",
            (registration_id,),
        ).fetchone()

        if not row:
            abort(404)

        if request.method == "POST":
            # In production, payment must be confirmed by a signed gateway webhook, not by a browser button.
            action = request.form.get("action")
            if action == "success":
                conn.execute(
                    "UPDATE registrations SET payment_status = ? WHERE registration_id = ?",
                    ("Paid", registration_id),
                )
                conn.commit()
                return redirect(url_for("confirmation", registration_id=registration_id))
            if action == "failure":
                conn.execute(
                    "UPDATE registrations SET payment_status = ? WHERE registration_id = ?",
                    ("Payment Failed", registration_id),
                )
                conn.commit()
                return redirect(url_for("payment", registration_id=registration_id))
            if action == "retry":
                conn.execute(
                    "UPDATE registrations SET payment_status = ? WHERE registration_id = ?",
                    ("Payment Pending", registration_id),
                )
                conn.commit()
                return redirect(url_for("payment", registration_id=registration_id))
    finally:
        conn.close()

    registration = dict(row)
    category_title = CATEGORIES.get(registration["category"], {}).get(
        "title", registration["category"]
    )
    return render_template(
        "payment.html",
        registration=registration,
        category_title=category_title,
    )


@app.route("/confirmation/<registration_id>")
def confirmation(registration_id):
    """Step 7: Registration Confirmation page."""
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM registrations WHERE registration_id = ?",
            (registration_id,),
        ).fetchone()
    finally:
        conn.close()

    if not row:
        abort(404)

    registration = dict(row)
    category_title = CATEGORIES.get(registration["category"], {}).get(
        "title", registration["category"]
    )
    return render_template(
        "confirmation.html",
        registration=registration,
        category_title=category_title,
    )


@app.route("/admin")
def admin_dashboard():
    """Step 8: Simple Admin page with filters, search, details view, and status updates."""
    category_filter = (request.args.get("category") or "").strip()
    payment_filter = (request.args.get("payment_status") or "").strip()
    enrolment_filter = (request.args.get("enrolment_status") or "").strip()
    search_query = (request.args.get("q") or "").strip()

    sql = "SELECT * FROM registrations WHERE 1=1"
    params = []

    if category_filter:
        sql += " AND category = ?"
        params.append(category_filter)
    if payment_filter:
        sql += " AND payment_status = ?"
        params.append(payment_filter)
    if enrolment_filter:
        sql += " AND enrolment_status = ?"
        params.append(enrolment_filter)
    if search_query:
        sql += " AND (LOWER(full_name) LIKE ? OR LOWER(registration_id) LIKE ?)"
        like_term = f"%{search_query.lower()}%"
        params.extend([like_term, like_term])

    sql += " ORDER BY id DESC"

    conn = get_connection()
    try:
        rows = conn.execute(sql, params).fetchall()
    finally:
        conn.close()

    registrations = []
    for row in rows:
        item = dict(row)
        item["category_title"] = CATEGORIES.get(item["category"], {}).get(
            "title", item["category"]
        )
        try:
            item["parsed_form_data"] = json.loads(item["form_data"])
        except (ValueError, TypeError):
            item["parsed_form_data"] = {}
        registrations.append(item)

    return render_template(
        "admin.html",
        registrations=registrations,
        categories=CATEGORIES,
        payment_statuses=PAYMENT_STATUSES,
        enrolment_statuses=ENROLMENT_STATUSES,
        filters={
            "category": category_filter,
            "payment_status": payment_filter,
            "enrolment_status": enrolment_filter,
            "q": search_query,
        },
    )


@app.route("/admin/update-status/<registration_id>", methods=["POST"])
def admin_update_status(registration_id):
    """Update enrolment status from the admin table dropdown."""
    new_status = (request.form.get("enrolment_status") or "").strip()
    if new_status not in ENROLMENT_STATUSES:
        abort(400, description="Invalid enrolment status.")

    conn = get_connection()
    try:
        conn.execute(
            "UPDATE registrations SET enrolment_status = ? WHERE registration_id = ?",
            (new_status, registration_id),
        )
        conn.commit()
    finally:
        conn.close()

    # Preserve active filters when redirecting back to /admin
    return redirect(
        url_for(
            "admin_dashboard",
            category=request.form.get("filter_category", ""),
            payment_status=request.form.get("filter_payment_status", ""),
            enrolment_status=request.form.get("filter_enrolment_status", ""),
            q=request.form.get("filter_q", ""),
        )
    )


# Initialize database tables and seed data whenever the app is imported/started
init_db()

if __name__ == "__main__":
    app.run(debug=True, port=5000)
