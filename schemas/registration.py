"""
Server-side Pydantic validation schemas for all four inventor categories (Phase 2).
Enforces Indian 10-digit mobile numbers, email formats, trimmed text,
category/class-consistent DOB checks, employer sponsorship GSTIN, and shared Step 2 fields.
"""

import re
from datetime import date, datetime
from typing import List, Optional
from pydantic import BaseModel, Field, ValidationError, field_validator, model_validator

TECH_INTERESTS = [
    "AI & Machine Learning",
    "Telecom & Wireless",
    "IoT & Smart Systems",
    "Computing & Electronics",
    "Software & Digital Technologies",
    "Networking & Cybersecurity",
    "Other",
]

GUARDIAN_RELATIONSHIPS = ["Mother", "Father", "Legal Guardian"]

BATCH_MODES = [
    "Weekday Evening – Live Online",
    "Weekend – Live Online",
    "Hybrid – Bengaluru Campus & Online",
]

REFERRAL_SOURCES = [
    "Search Engine (Google)",
    "School / College Outreach",
    "LinkedIn",
    "Faculty / Mentor Referral",
    "Peer / Colleague",
    "Workshop / Seminar",
    "Other",
]

INDUSTRY_SECTORS = [
    "Telecom & Networking",
    "Semiconductors & Electronics",
    "AI, Data & Software",
    "IoT, Robotics & Manufacturing",
    "Cybersecurity",
    "Healthcare & BioTech",
    "Energy & Sustainability",
    "FinTech & Enterprise",
    "Other",
]

EMAIL_REGEX = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
INDIAN_MOBILE_REGEX = re.compile(r"^[6-9]\d{9}$")
GSTIN_REGEX = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}$")
CONSUMER_EMAIL_DOMAINS = {"gmail.com", "yahoo.com", "hotmail.com", "outlook.com", "rediffmail.com"}


def parse_dob_and_age(dob_str: str) -> int:
    """Parse YYYY-MM-DD and return calculated age; raises ValueError if invalid."""
    cleaned = (dob_str or "").strip()
    if not cleaned:
        raise ValueError("Date of birth is required.")
    try:
        dob_date = datetime.strptime(cleaned, "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValueError("Please enter a valid date of birth (YYYY-MM-DD).") from exc

    today = date.today()
    if dob_date >= today:
        raise ValueError("Date of birth must be in the past.")

    return today.year - dob_date.year - (
        (today.month, today.day) < (dob_date.month, dob_date.day)
    )


def _clean_text(value: Optional[str], label: str, min_len: int = 1) -> str:
    cleaned = (value or "").strip()
    if not cleaned:
        raise ValueError(f"{label} is required.")
    if len(cleaned) < min_len:
        raise ValueError(f"{label} must be at least {min_len} characters.")
    return cleaned


def _validate_email(value: Optional[str], label: str, required: bool = True) -> str:
    cleaned = (value or "").strip().lower()
    if not cleaned:
        if required:
            raise ValueError(f"{label} is required.")
        return ""
    if not EMAIL_REGEX.match(cleaned):
        raise ValueError(f"Please enter a valid {label.lower()}.")
    return cleaned


def _validate_indian_mobile(value: Optional[str], label: str) -> str:
    cleaned = (value or "").strip()
    if not cleaned:
        raise ValueError(f"{label} is required.")
    if not INDIAN_MOBILE_REGEX.match(cleaned):
        raise ValueError(
            f"{label} must be a valid 10-digit Indian mobile number (starting with 6–9)."
        )
    return cleaned


class SharedRegistrationMixin(BaseModel):
    """Fields collected in Step 2 & Step 3 across all four categories."""

    technology_interests: List[str] = Field(default_factory=list)
    whatsapp_number: str
    preferred_batch_mode: str
    referral_source: str
    coupon_code: str = ""
    terms_accepted: bool
    refund_policy_accepted: bool
    declaration_accepted: bool

    @field_validator("technology_interests")
    @classmethod
    def check_interests(cls, v):
        return [item for item in v if item in TECH_INTERESTS]

    @field_validator("whatsapp_number")
    @classmethod
    def check_whatsapp(cls, v):
        return _validate_indian_mobile(v, "WhatsApp number")

    @field_validator("preferred_batch_mode")
    @classmethod
    def check_batch_mode(cls, v):
        cleaned = (v or "").strip()
        if cleaned not in BATCH_MODES:
            raise ValueError("Please select a preferred batch / mode.")
        return cleaned

    @field_validator("referral_source")
    @classmethod
    def check_referral_source(cls, v):
        cleaned = (v or "").strip()
        if cleaned not in REFERRAL_SOURCES:
            raise ValueError("Please select how you heard about HNNOIX.")
        return cleaned

    @field_validator("coupon_code")
    @classmethod
    def check_coupon(cls, v):
        return (v or "").strip().upper()

    @field_validator("terms_accepted")
    @classmethod
    def check_terms(cls, v):
        if not v:
            raise ValueError("You must acknowledge the Terms and Privacy Policy.")
        return True

    @field_validator("refund_policy_accepted")
    @classmethod
    def check_refund_policy(cls, v):
        if not v:
            raise ValueError("You must acknowledge the Refund Policy before proceeding to payment.")
        return True

    @field_validator("declaration_accepted")
    @classmethod
    def check_declaration(cls, v):
        if not v:
            raise ValueError("You must accept the declaration.")
        return True


class JuniorRegistrationSchema(SharedRegistrationMixin):
    student_full_name: str
    dob: str
    student_class: str
    school_name: str
    city: str
    state: str
    country: str = "India"
    parent_name: str
    guardian_relationship: str
    parent_email: str
    parent_mobile: str
    emergency_contact: str
    student_email: str = ""
    parent_consent: bool
    age: Optional[int] = None

    @field_validator("student_full_name")
    @classmethod
    def check_student_name(cls, v):
        return _clean_text(v, "Student full name", min_len=2)

    @field_validator("student_class")
    @classmethod
    def check_class(cls, v):
        cleaned = (v or "").strip()
        if cleaned not in ("6", "7", "8", "9", "10", "11", "12"):
            raise ValueError("Please select a class (6 to 12).")
        return cleaned

    @field_validator("school_name")
    @classmethod
    def check_school(cls, v):
        return _clean_text(v, "School name")

    @field_validator("city")
    @classmethod
    def check_city(cls, v):
        return _clean_text(v, "City")

    @field_validator("state")
    @classmethod
    def check_state(cls, v):
        return _clean_text(v, "State")

    @field_validator("country")
    @classmethod
    def check_country(cls, v):
        return _clean_text(v, "Country")

    @field_validator("parent_name")
    @classmethod
    def check_parent_name(cls, v):
        return _clean_text(v, "Parent/guardian name")

    @field_validator("guardian_relationship")
    @classmethod
    def check_relationship(cls, v):
        cleaned = (v or "").strip()
        if cleaned not in GUARDIAN_RELATIONSHIPS:
            raise ValueError("Please select parent/guardian relationship.")
        return cleaned

    @field_validator("parent_email")
    @classmethod
    def check_parent_email(cls, v):
        return _validate_email(v, "Parent/guardian email", required=True)

    @field_validator("parent_mobile")
    @classmethod
    def check_parent_mobile(cls, v):
        return _validate_indian_mobile(v, "Parent/guardian mobile")

    @field_validator("emergency_contact")
    @classmethod
    def check_emergency(cls, v):
        return _validate_indian_mobile(v, "Emergency contact")

    @field_validator("student_email")
    @classmethod
    def check_student_email(cls, v):
        return _validate_email(v, "Student email", required=False)

    @field_validator("parent_consent")
    @classmethod
    def check_parent_consent(cls, v):
        if not v:
            raise ValueError("Parent/guardian consent is required.")
        return True

    @model_validator(mode="after")
    def validate_dob_matches_class(self):
        age = parse_dob_and_age(self.dob)
        cls_num = int(self.student_class)
        min_age = cls_num + 3
        max_age = min(20, cls_num + 9)
        if age < min_age or age > max_age:
            raise ValueError(
                f"Date of birth (age {age}) is inconsistent with Class {cls_num} "
                f"(expected age {min_age}–{max_age})."
            )
        self.age = age
        return self


class CollegeRegistrationSchema(SharedRegistrationMixin):
    full_name: str
    dob: str
    college_name: str
    enrolment_number: str
    course: str
    branch: str
    year: str
    expected_graduation_year: str
    city: str
    state: str
    email: str
    mobile: str
    age: Optional[int] = None

    @field_validator("full_name")
    @classmethod
    def check_name(cls, v):
        return _clean_text(v, "Full name", min_len=2)

    @field_validator("dob")
    @classmethod
    def check_dob(cls, v):
        age = parse_dob_and_age(v)
        if age < 15 or age > 60:
            raise ValueError(
                f"Date of birth (age {age}) is inconsistent with College Student category (expected age 15–60)."
            )
        return v.strip()

    @field_validator("college_name")
    @classmethod
    def check_college(cls, v):
        return _clean_text(v, "College/University name")

    @field_validator("enrolment_number")
    @classmethod
    def check_enrolment_no(cls, v):
        return _clean_text(v, "College enrolment / ID number", min_len=3)

    @field_validator("course")
    @classmethod
    def check_course(cls, v):
        return _clean_text(v, "Course")

    @field_validator("branch")
    @classmethod
    def check_branch(cls, v):
        return _clean_text(v, "Branch")

    @field_validator("year")
    @classmethod
    def check_year(cls, v):
        cleaned = (v or "").strip()
        if cleaned not in ("1", "2", "3", "4", "5"):
            raise ValueError("Please select a year (1 to 5).")
        return cleaned

    @field_validator("expected_graduation_year")
    @classmethod
    def check_grad_year(cls, v):
        cleaned = (v or "").strip()
        if not cleaned.isdigit() or not (2025 <= int(cleaned) <= 2033):
            raise ValueError("Please select a valid expected graduation year.")
        return cleaned

    @field_validator("city")
    @classmethod
    def check_city(cls, v):
        return _clean_text(v, "City")

    @field_validator("state")
    @classmethod
    def check_state(cls, v):
        return _clean_text(v, "State")

    @field_validator("email")
    @classmethod
    def check_email(cls, v):
        return _validate_email(v, "Email", required=True)

    @field_validator("mobile")
    @classmethod
    def check_mobile(cls, v):
        return _validate_indian_mobile(v, "Mobile")

    @model_validator(mode="after")
    def populate_age(self):
        self.age = parse_dob_and_age(self.dob)
        return self


class FacultyRegistrationSchema(SharedRegistrationMixin):
    full_name: str
    institution: str
    department: str
    designation: str
    qualification: str
    research_areas: str
    years_of_experience: float | int | str
    employee_id: str = ""
    orcid_or_publications: str = ""
    email: str
    mobile: str

    @field_validator("full_name")
    @classmethod
    def check_name(cls, v):
        return _clean_text(v, "Full name", min_len=2)

    @field_validator("institution")
    @classmethod
    def check_institution(cls, v):
        return _clean_text(v, "Institution")

    @field_validator("department")
    @classmethod
    def check_department(cls, v):
        return _clean_text(v, "Department")

    @field_validator("designation")
    @classmethod
    def check_designation(cls, v):
        return _clean_text(v, "Designation")

    @field_validator("qualification")
    @classmethod
    def check_qualification(cls, v):
        return _clean_text(v, "Qualification")

    @field_validator("research_areas")
    @classmethod
    def check_research(cls, v):
        return _clean_text(v, "Research areas")

    @field_validator("years_of_experience")
    @classmethod
    def check_experience(cls, v):
        cleaned = str(v if v is not None else "").strip()
        if cleaned == "":
            raise ValueError("Years of experience is required.")
        try:
            years = float(cleaned)
        except ValueError as exc:
            raise ValueError("Years of experience must be a valid number.") from exc
        if years < 0 or years > 70:
            raise ValueError("Years of experience must be between 0 and 70.")
        return int(years) if years.is_integer() else years

    @field_validator("employee_id")
    @classmethod
    def clean_employee_id(cls, v):
        return (v or "").strip()

    @field_validator("orcid_or_publications")
    @classmethod
    def clean_orcid(cls, v):
        return (v or "").strip()

    @field_validator("email")
    @classmethod
    def check_email(cls, v):
        return _validate_email(v, "Email", required=True)

    @field_validator("mobile")
    @classmethod
    def check_mobile(cls, v):
        return _validate_indian_mobile(v, "Mobile")

    @model_validator(mode="after")
    def require_employee_id_or_institutional_email(self):
        domain = self.email.split("@")[-1].lower() if "@" in self.email else ""
        if not self.employee_id and domain in CONSUMER_EMAIL_DOMAINS:
            raise ValueError(
                "Please provide your Employee ID when registering with a personal email address (or use an institutional email)."
            )
        return self


class ProfessionalRegistrationSchema(SharedRegistrationMixin):
    full_name: str
    organisation: str
    designation: str
    industry_sector: str
    years_of_experience: float | int | str
    domain_expertise: str
    linkedin_url: str = ""
    employer_sponsoring: bool = False
    sponsor_company_name: str = ""
    sponsor_gstin: str = ""
    sponsor_billing_contact: str = ""
    email: str
    mobile: str

    @field_validator("full_name")
    @classmethod
    def check_name(cls, v):
        return _clean_text(v, "Full name", min_len=2)

    @field_validator("organisation")
    @classmethod
    def check_org(cls, v):
        return _clean_text(v, "Organisation")

    @field_validator("designation")
    @classmethod
    def check_designation(cls, v):
        return _clean_text(v, "Designation")

    @field_validator("industry_sector")
    @classmethod
    def check_sector(cls, v):
        cleaned = (v or "").strip()
        if cleaned not in INDUSTRY_SECTORS:
            raise ValueError("Please select your industry sector.")
        return cleaned

    @field_validator("years_of_experience")
    @classmethod
    def check_experience(cls, v):
        cleaned = str(v if v is not None else "").strip()
        if cleaned == "":
            raise ValueError("Years of experience is required.")
        try:
            years = float(cleaned)
        except ValueError as exc:
            raise ValueError("Years of experience must be a valid number.") from exc
        if years < 0 or years > 70:
            raise ValueError("Years of experience must be between 0 and 70.")
        return int(years) if years.is_integer() else years

    @field_validator("domain_expertise")
    @classmethod
    def check_domain(cls, v):
        return _clean_text(v, "Domain expertise")

    @field_validator("linkedin_url")
    @classmethod
    def check_linkedin(cls, v):
        cleaned = (v or "").strip()
        if cleaned and not cleaned.startswith(("http://", "https://")):
            raise ValueError("LinkedIn URL must start with http:// or https://.")
        return cleaned

    @field_validator("email")
    @classmethod
    def check_email(cls, v):
        return _validate_email(v, "Email", required=True)

    @field_validator("mobile")
    @classmethod
    def check_mobile(cls, v):
        return _validate_indian_mobile(v, "Mobile")

    @model_validator(mode="after")
    def validate_sponsorship_fields(self):
        if self.employer_sponsoring:
            self.sponsor_company_name = _clean_text(
                self.sponsor_company_name, "Sponsoring company name"
            )
            gstin = (self.sponsor_gstin or "").strip().upper()
            if not gstin or not GSTIN_REGEX.match(gstin):
                raise ValueError(
                    "Please enter a valid 15-character GSTIN (e.g. 29ABCDE1234F1Z5)."
                )
            self.sponsor_gstin = gstin
            self.sponsor_billing_contact = _clean_text(
                self.sponsor_billing_contact, "Billing contact"
            )
        return self


def validate_registration_payload(category: str, form):
    """
    Validate submitted form against the category's Pydantic schema.
    Returns (record_dict, values_dict, errors_dict).
    """
    shared_keys = [
        "technology_interests",
        "whatsapp_number",
        "preferred_batch_mode",
        "referral_source",
        "coupon_code",
        "terms_accepted",
        "refund_policy_accepted",
        "declaration_accepted",
    ]
    cat_keys = {
        "junior": [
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
            "student_email",
            "parent_consent",
        ],
        "college": [
            "full_name",
            "dob",
            "college_name",
            "enrolment_number",
            "course",
            "branch",
            "year",
            "expected_graduation_year",
            "city",
            "state",
            "email",
            "mobile",
        ],
        "faculty": [
            "full_name",
            "institution",
            "department",
            "designation",
            "qualification",
            "research_areas",
            "years_of_experience",
            "employee_id",
            "orcid_or_publications",
            "email",
            "mobile",
        ],
        "professional": [
            "full_name",
            "organisation",
            "designation",
            "industry_sector",
            "years_of_experience",
            "domain_expertise",
            "linkedin_url",
            "employer_sponsoring",
            "sponsor_company_name",
            "sponsor_gstin",
            "sponsor_billing_contact",
            "email",
            "mobile",
        ],
    }

    raw = {}
    for key in cat_keys[category] + shared_keys:
        if hasattr(form, "getlist") and key == "technology_interests":
            raw[key] = form.getlist(key)
        else:
            raw[key] = form.get(key)

    for cb in (
        "parent_consent",
        "terms_accepted",
        "refund_policy_accepted",
        "declaration_accepted",
        "employer_sponsoring",
    ):
        if cb in raw:
            raw[cb] = raw[cb] in (True, "on", "true", "1", "yes")

    if raw.get("technology_interests") is None:
        raw["technology_interests"] = []
    for opt_str in (
        "country",
        "student_email",
        "coupon_code",
        "employee_id",
        "orcid_or_publications",
        "linkedin_url",
        "sponsor_company_name",
        "sponsor_gstin",
        "sponsor_billing_contact",
    ):
        if opt_str in raw and raw[opt_str] is None:
            raw[opt_str] = ""

    values = {k: ("" if v is None else v) for k, v in raw.items()}

    schema_map = {
        "junior": JuniorRegistrationSchema,
        "college": CollegeRegistrationSchema,
        "faculty": FacultyRegistrationSchema,
        "professional": ProfessionalRegistrationSchema,
    }
    schema_cls = schema_map[category]

    errors = {}
    try:
        model = schema_cls(**raw)
    except ValidationError as exc:
        for err in exc.errors():
            loc = err.get("loc") or ()
            msg = err.get("msg", "Invalid input.")
            if msg.startswith("Value error, "):
                msg = msg[len("Value error, ") :]
            if loc:
                errors.setdefault(str(loc[0]), msg)
            else:
                # Model-level validation errors
                fallback = (
                    "employee_id"
                    if "Employee ID" in msg
                    else "sponsor_gstin"
                    if "GSTIN" in msg
                    else "dob"
                )
                errors.setdefault(fallback, msg)
        return None, values, errors

    data = model.model_dump()
    if category == "junior":
        record = {
            "full_name": data["student_full_name"],
            "dob": data["dob"],
            "age": data["age"],
            "email": data["parent_email"],
            "mobile": data["parent_mobile"],
            "student_class": data["student_class"],
            "form_data": data,
        }
    elif category == "college":
        record = {
            "full_name": data["full_name"],
            "dob": data["dob"],
            "age": data["age"],
            "email": data["email"],
            "mobile": data["mobile"],
            "student_class": None,
            "form_data": data,
        }
    else:
        record = {
            "full_name": data["full_name"],
            "dob": None,
            "age": None,
            "email": data["email"],
            "mobile": data["mobile"],
            "student_class": None,
            "form_data": data,
        }

    return record, values, errors
