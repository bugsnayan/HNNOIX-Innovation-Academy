"""
SQLAlchemy ORM models for HNNOIX Innovation Academy (PostgreSQL + SQLite compatible).
"""

from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import declarative_base

Base = declarative_base()


def utc_now():
    """Return timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class Programme(Base):
    """Programme & fee configuration table (versioned)."""

    __tablename__ = "programmes"

    id = Column(Integer, primary_key=True, autoincrement=True)
    programme = Column(String(120), nullable=False)
    category = Column(String(40), nullable=False, index=True)
    class_group = Column(String(20), nullable=False)
    fee = Column(Integer, nullable=False)
    duration = Column(String(40), nullable=False)
    gst_rate = Column(Float, nullable=False, default=18.0)
    gst_treatment = Column(String(20), nullable=False, default="inclusive")
    effective_from = Column(String(20), nullable=True)
    version = Column(Integer, nullable=False, default=1)
    updated_by_email = Column(String(180), nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class RegistrationSequence(Base):
    """Atomic counter per category for race-safe Registration ID generation."""

    __tablename__ = "registration_sequences"

    category = Column(String(40), primary_key=True)
    prefix = Column(String(16), nullable=False, unique=True)
    last_number = Column(Integer, nullable=False, default=0)


class Registration(Base):
    """Inventor registration records across all four categories."""

    __tablename__ = "registrations"

    id = Column(Integer, primary_key=True, autoincrement=True)
    registration_id = Column(String(32), unique=True, nullable=False, index=True)
    category = Column(String(40), nullable=False, index=True)
    programme = Column(String(120), nullable=False)
    fee = Column(Integer, nullable=False)
    base_fee = Column(Integer, nullable=True)
    discount_amount = Column(Integer, nullable=False, default=0)
    coupon_code = Column(String(40), nullable=True)
    gst_rate = Column(Float, nullable=False, default=18.0)
    gst_amount = Column(Integer, nullable=False, default=0)
    gst_treatment = Column(String(20), nullable=False, default="inclusive")
    refund_policy_accepted = Column(Boolean, nullable=False, default=True)
    receipt_number = Column(String(40), unique=True, nullable=True)
    full_name = Column(String(150), nullable=False)
    dob = Column(String(20), nullable=True)
    age = Column(Integer, nullable=True)
    email = Column(String(180), nullable=False, index=True)
    mobile = Column(String(20), nullable=False, index=True)
    form_data = Column(Text, nullable=False)
    consent_version = Column(String(20), nullable=False)
    consent_timestamp = Column(String(40), nullable=False)
    payment_status = Column(String(40), nullable=False, index=True, default="Payment Pending")
    enrolment_status = Column(String(40), nullable=False, index=True, default="Submitted")
    waiver_id = Column(Integer, ForeignKey("waivers.id"), nullable=True)
    batch_id = Column(Integer, ForeignKey("batches.id"), nullable=True, index=True)
    created_at = Column(String(40), nullable=False)
    updated_at = Column(String(40), nullable=True)


class StaffUser(Base):
    """Staff accounts for /admin authentication and RBAC (separate from applicants)."""

    __tablename__ = "staff_users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    email = Column(String(180), unique=True, nullable=False, index=True)
    full_name = Column(String(120), nullable=False)
    role = Column(String(50), nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    totp_secret = Column(String(64), nullable=True)
    mfa_enabled = Column(Boolean, nullable=False, default=False)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    last_login_at = Column(DateTime(timezone=True), nullable=True)


class AuditLog(Base):
    """Immutable audit log for security-sensitive actions."""

    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    actor_id = Column(Integer, ForeignKey("staff_users.id"), nullable=True)
    actor_email = Column(String(180), nullable=False)
    actor_role = Column(String(50), nullable=False)
    action = Column(String(60), nullable=False, index=True)
    record_type = Column(String(40), nullable=False)
    record_id = Column(String(64), nullable=True, index=True)
    old_value = Column(Text, nullable=True)
    new_value = Column(Text, nullable=True)
    reason = Column(Text, nullable=True)
    ip_address = Column(String(64), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now, index=True)


class PaymentOrder(Base):
    """Server-side payment gateway orders (e.g. Razorpay test mode)."""

    __tablename__ = "payment_orders"

    id = Column(Integer, primary_key=True, autoincrement=True)
    registration_id = Column(String(32), nullable=False, index=True)
    provider = Column(String(30), nullable=False, default="razorpay")
    gateway_order_id = Column(String(120), unique=True, nullable=False, index=True)
    gateway_payment_id = Column(String(120), unique=True, nullable=True)
    amount_paise = Column(Integer, nullable=False)
    currency = Column(String(10), nullable=False, default="INR")
    status = Column(String(30), nullable=False, default="created")
    reconciled = Column(Boolean, nullable=False, default=False)
    settlement_status = Column(String(30), nullable=False, default="Pending")
    raw_payload = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)


class WebhookEvent(Base):
    """Idempotency ledger for gateway webhooks."""

    __tablename__ = "webhook_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    provider = Column(String(30), nullable=False, default="razorpay")
    event_id = Column(String(160), unique=True, nullable=False, index=True)
    event_type = Column(String(80), nullable=False)
    payload_hash = Column(String(64), nullable=False)
    status = Column(String(30), nullable=False, default="processed")
    processed_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class Waiver(Base):
    """Documented fee waivers/scholarships recorded by Finance or Super Admin."""

    __tablename__ = "waivers"

    id = Column(Integer, primary_key=True, autoincrement=True)
    registration_id = Column(String(32), nullable=False, index=True)
    waiver_type = Column(String(30), nullable=False)
    amount = Column(Integer, nullable=False)
    reason = Column(Text, nullable=False)
    reference_code = Column(String(64), nullable=True)
    approved_by_id = Column(Integer, ForeignKey("staff_users.id"), nullable=False)
    approved_by_email = Column(String(180), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class RateLimitHit(Base):
    """Database-backed sliding-window rate limiter buckets."""

    __tablename__ = "rate_limit_hits"

    id = Column(Integer, primary_key=True, autoincrement=True)
    bucket_key = Column(String(160), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now, index=True)


class RegistrationDraft(Base):
    """Save-and-resume draft storage for multi-step registration forms."""

    __tablename__ = "registration_drafts"

    draft_token = Column(String(64), primary_key=True)
    category = Column(String(40), nullable=False, index=True)
    current_step = Column(Integer, nullable=False, default=1)
    draft_data = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)


class OtpChallenge(Base):
    """OTP verification challenges for Junior parent mobile & Track Registration."""

    __tablename__ = "otp_challenges"

    id = Column(Integer, primary_key=True, autoincrement=True)
    purpose = Column(String(40), nullable=False, index=True)
    identifier = Column(String(120), nullable=False, index=True)
    target_contact = Column(String(180), nullable=False)
    otp_hash = Column(String(128), nullable=False)
    verified = Column(Boolean, nullable=False, default=False)
    attempts = Column(Integer, nullable=False, default=0)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class Coupon(Base):
    """Configurable referral / discount coupons."""

    __tablename__ = "coupons"

    id = Column(Integer, primary_key=True, autoincrement=True)
    code = Column(String(40), unique=True, nullable=False, index=True)
    discount_type = Column(String(20), nullable=False)  # 'flat' or 'percent'
    discount_value = Column(Integer, nullable=False)
    applicable_category = Column(String(40), nullable=False, default="all")
    is_active = Column(Boolean, nullable=False, default=True)
    max_uses = Column(Integer, nullable=True)
    used_count = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class RegistrationDocument(Base):
    """Uploaded applicant documents (e.g. College ID card)."""

    __tablename__ = "registration_documents"

    id = Column(Integer, primary_key=True, autoincrement=True)
    registration_id = Column(String(32), nullable=False, index=True)
    doc_type = Column(String(40), nullable=False)
    original_filename = Column(String(255), nullable=False)
    stored_path = Column(String(500), nullable=False)
    mime_type = Column(String(120), nullable=False)
    size_bytes = Column(Integer, nullable=False)
    uploaded_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class EmailLog(Base):
    """Log of confirmation, receipt, and payment reminder emails."""

    __tablename__ = "email_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    registration_id = Column(String(32), nullable=False, index=True)
    recipient_email = Column(String(180), nullable=False)
    template_name = Column(String(60), nullable=False)
    subject = Column(String(200), nullable=False)
    body_preview = Column(Text, nullable=False)
    provider = Column(String(40), nullable=False, default="sandbox")
    status = Column(String(30), nullable=False, default="sandbox_logged")
    reminder_hour = Column(Integer, nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class Batch(Base):
    """Cohort / Batch definitions managed by Academy Admin."""

    __tablename__ = "batches"

    id = Column(Integer, primary_key=True, autoincrement=True)
    code = Column(String(40), unique=True, nullable=False, index=True)
    name = Column(String(120), nullable=False)
    programme = Column(String(120), nullable=False)
    category = Column(String(40), nullable=False, default="all")
    mode = Column(String(80), nullable=False)
    start_date = Column(String(20), nullable=False)
    end_date = Column(String(20), nullable=False)
    capacity = Column(Integer, nullable=False, default=30)
    auto_promote_waitlist = Column(Boolean, nullable=False, default=False)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class RegistrationNote(Base):
    """Internal staff notes on a registration."""

    __tablename__ = "registration_notes"

    id = Column(Integer, primary_key=True, autoincrement=True)
    registration_id = Column(String(32), nullable=False, index=True)
    author_id = Column(Integer, ForeignKey("staff_users.id"), nullable=True)
    author_email = Column(String(180), nullable=False)
    author_role = Column(String(50), nullable=False)
    note = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class RefundRequest(Base):
    """Refund workflow requests & approvals managed by Finance User / Super Admin."""

    __tablename__ = "refund_requests"

    id = Column(Integer, primary_key=True, autoincrement=True)
    registration_id = Column(String(32), nullable=False, index=True)
    payment_order_id = Column(Integer, ForeignKey("payment_orders.id"), nullable=True)
    amount = Column(Integer, nullable=False)
    refund_type = Column(String(20), nullable=False)  # Full or Partial
    reason = Column(Text, nullable=False)
    status = Column(String(30), nullable=False, default="Requested")  # Requested, Processed, Rejected
    requested_by_email = Column(String(180), nullable=False)
    approved_by_email = Column(String(180), nullable=True)
    gateway_refund_id = Column(String(120), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)


class EmailTemplate(Base):
    """Editable communication template metadata."""

    __tablename__ = "email_templates"

    id = Column(Integer, primary_key=True, autoincrement=True)
    template_key = Column(String(60), unique=True, nullable=False, index=True)
    subject_template = Column(String(200), nullable=False)
    body_intro = Column(Text, nullable=False)
    is_active = Column(Boolean, nullable=False, default=True)
    updated_by_email = Column(String(180), nullable=True)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)


class PolicySetting(Base):
    """Versioned academy policy configuration (e.g. refund policy text)."""

    __tablename__ = "policy_settings"

    key = Column(String(60), primary_key=True)
    value = Column(Text, nullable=False)
    version = Column(Integer, nullable=False, default=1)
    updated_by_email = Column(String(180), nullable=True)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)


class ContactMessage(Base):
    """Public Contact Us inquiries persisted for staff triage and audit."""

    __tablename__ = "contact_messages"

    id = Column(Integer, primary_key=True)
    reference_code = Column(String(24), unique=True, nullable=False, index=True)
    full_name = Column(String(140), nullable=False)
    email = Column(String(180), nullable=False, index=True)
    phone = Column(String(30), nullable=True)
    organisation = Column(String(180), nullable=True)
    interest = Column(String(80), nullable=False, index=True)
    message = Column(Text, nullable=False)
    routed_to = Column(String(180), nullable=False)
    consent_given = Column(Boolean, nullable=False, default=True)
    email_delivery_status = Column(String(40), nullable=False, default="pending")
    status = Column(String(30), nullable=False, default="New", index=True)
    admin_notes = Column(Text, nullable=True)
    ip_address = Column(String(64), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now, index=True)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)
