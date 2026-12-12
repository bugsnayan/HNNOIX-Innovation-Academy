"""
Public registration, OTP verification, coupons, save-and-resume drafts,
Razorpay payment checkout, webhook, tracking, policy pages, and reminders.
Preserves all existing routes:
  /, /register/junior, /register/college, /register/faculty, /register/professional
"""

import json
import re
import secrets
from datetime import datetime, timezone
from flask import (
    Blueprint,
    abort,
    jsonify,
    redirect,
    render_template,
    request,
    session as flask_session,
    url_for,
)

from category_themes import get_category_theme, load_category_themes
from config import Config
from content_loader import load_content
from db import (
    generate_registration_id,
    get_junior_fee_map,
    get_programme_config,
    get_session,
)
from models import (
    ContactMessage,
    Coupon,
    PaymentOrder,
    Programme,
    Registration,
    RegistrationDocument,
    RegistrationDraft,
)
from schemas.registration import (
    BATCH_MODES,
    GUARDIAN_RELATIONSHIPS,
    INDUSTRY_SECTORS,
    REFERRAL_SOURCES,
    TECH_INTERESTS,
    validate_registration_payload,
)
from services.audit_service import get_client_ip
from services.captcha_service import get_captcha_token_from_request, verify_captcha
from services.email_service import (
    resolve_contact_destination,
    send_contact_emails,
    send_registration_email,
)
from services.fee_service import calculate_fee_summary
from services.otp_service import is_otp_verified, send_otp, verify_otp
from services.payment_service import (
    create_razorpay_order,
    mark_order_paid_from_verification,
    process_webhook_event,
    verify_checkout_hmac,
)
from services.rate_limit import check_rate_limit
from services.reminder_service import dispatch_payment_reminders
from services.storage_service import validate_and_save_document

public_bp = Blueprint("public", __name__)

CATEGORIES = {
    "junior": {
        "key": "junior",
        "title": "Junior Inventor",
        "description": "School students building early engineering skills.",
        "programme": "Junior Inventor Initiative",
        "duration": "3 months",
        "eligibility": "Classes 6–12",
    },
    "college": {
        "key": "college",
        "title": "College Student",
        "description": "UG and PG students turning coursework into documented inventions.",
        "programme": "Certified Inventor Fellowship",
        "duration": "3 months",
        "eligibility": "Enrolled UG/PG students",
    },
    "faculty": {
        "key": "faculty",
        "title": "Faculty / Researcher",
        "description": "Researchers turning lab work into defensible technical disclosures.",
        "programme": "Certified Inventor Fellowship",
        "duration": "3 months",
        "eligibility": "Faculty & researchers",
    },
    "professional": {
        "key": "professional",
        "title": "Industry Professional",
        "description": "Engineers documenting applied experience as clear technical disclosures.",
        "programme": "Certified Inventor Fellowship",
        "duration": "3 months",
        "eligibility": "Working professionals",
    },
}


# ---------------------------------------------------------------------------
# Home & Institutional Policy Pages
# ---------------------------------------------------------------------------

@public_bp.route("/")
def index():
    """Home / Category Selection page with programme overview, comparison, trust block, and FAQs."""
    session = get_session()
    try:
        rows = (
            session.query(Programme)
            .filter(Programme.is_active.is_(True))
            .order_by(Programme.id)
            .all()
        )
    finally:
        session.close()

    fee_labels = {}
    fee_subnotes = {}
    junior_fee_values = []
    programme_fees = {"junior": {}}
    durations = {}
    all_fees = []
    for row in rows:
        durations[row.category] = row.duration
        all_fees.append(int(row.fee))
        if row.category == "junior":
            junior_fee_values.append(int(row.fee))
            programme_fees["junior"][row.class_group] = int(row.fee)
        else:
            fee_labels[row.category] = f"₹{row.fee:,}"
            programme_fees[row.category] = int(row.fee)
    if junior_fee_values:
        fee_labels["junior"] = f"₹{min(junior_fee_values):,} – ₹{max(junior_fee_values):,}"
        fee_subnotes["junior"] = "By class (6–8 / 9–12)"

    fee_range_label = (
        f"₹{min(all_fees):,} – ₹{max(all_fees):,}" if all_fees else "₹9,000 – ₹30,000"
    )
    comparison_rows = [
        {
            "category": CATEGORIES["junior"]["title"],
            "programme": CATEGORIES["junior"]["programme"],
            "eligibility": "Classes 6–12",
            "duration": durations.get("junior", CATEGORIES["junior"]["duration"]),
            "fees": [
                {"label": "Classes 6–8:", "amount": f"₹{programme_fees['junior'].get('6-8', 9000):,}"},
                {"label": "Classes 9–12:", "amount": f"₹{programme_fees['junior'].get('9-12', 12000):,}"},
            ],
            "verification": "Parent/guardian mobile OTP & consent",
        },
        {
            "category": CATEGORIES["college"]["title"],
            "programme": CATEGORIES["college"]["programme"],
            "eligibility": "UG / PG students",
            "duration": durations.get("college", CATEGORIES["college"]["duration"]),
            "fees": [{"label": None, "amount": f"₹{programme_fees.get('college', 18000):,}"}],
            "verification": "College enrolment number & ID upload",
        },
        {
            "category": CATEGORIES["faculty"]["title"],
            "programme": CATEGORIES["faculty"]["programme"],
            "eligibility": "Faculty & researchers",
            "duration": durations.get("faculty", CATEGORIES["faculty"]["duration"]),
            "fees": [{"label": None, "amount": f"₹{programme_fees.get('faculty', 24000):,}"}],
            "verification": "Employee ID or institutional email",
        },
        {
            "category": CATEGORIES["professional"]["title"],
            "programme": CATEGORIES["professional"]["programme"],
            "eligibility": "Working professionals",
            "duration": durations.get("professional", CATEGORIES["professional"]["duration"]),
            "fees": [{"label": None, "amount": f"₹{programme_fees.get('professional', 30000):,}"}],
            "verification": "Organisation details (optional GST invoicing)",
        },
    ]

    return render_template(
        "index.html",
        categories=CATEGORIES,
        themes=load_category_themes(),
        fee_labels=fee_labels,
        fee_subnotes=fee_subnotes,
        fee_range_label=fee_range_label,
        comparison_rows=comparison_rows,
        gst_rate=int(Config.GST_RATE_PERCENT) if Config.GST_RATE_PERCENT.is_integer() else Config.GST_RATE_PERCENT,
        gst_treatment=Config.GST_TREATMENT,
    )


@public_bp.route("/privacy")
def privacy_policy():
    return render_template("policy_privacy.html")


@public_bp.route("/terms")
def terms_page():
    return render_template("policy_terms.html")


@public_bp.route("/refund-policy")
def refund_policy_page():
    return render_template("policy_refund.html")


@public_bp.route("/about")
def about_redirect():
    return redirect(url_for("public.about_us"), code=301)


@public_bp.route("/about-us")
def about_us():
    about_cfg = load_content("about")
    ceo_cfg = load_content("about_ceo")
    latest_events = ceo_cfg.get("events", [])[:3]
    return render_template("about.html", about=about_cfg, latest_events=latest_events)


@public_bp.route("/about-ceo")
def about_ceo():
    ceo_cfg = load_content("about_ceo")
    return render_template("about_ceo.html", ceo=ceo_cfg)


@public_bp.route("/awards")
def awards():
    awards_cfg = load_content("awards")
    ceo_cfg = load_content("about_ceo")
    return render_template(
        "awards.html",
        awards=awards_cfg,
        verified_events_count=len(ceo_cfg.get("events", [])),
    )


_CONTACT_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_URL_ONLY_RE = re.compile(r"(https?://\S+|www\.\S+)", re.IGNORECASE)


@public_bp.route("/contact", methods=["GET", "POST"])
def contact():
    contact_cfg = load_content("contact")
    valid_interests = contact_cfg.get("interest_options", [])
    pre_interest = (request.args.get("interest") or "").strip()
    if pre_interest not in valid_interests:
        pre_interest = ""

    form_data = {
        "full_name": "",
        "email": "",
        "phone": "",
        "organisation": "",
        "interest": pre_interest or (valid_interests[0] if valid_interests else "General Enquiry"),
        "message": "",
        "consent": False,
    }
    errors = {}
    banner_error = None
    success_info = None
    http_status = 200

    if request.method == "POST":
        # Honeypot check (bots filling hidden "website" field)
        if (request.form.get("website") or "").strip():
            return (
                render_template(
                    "contact.html",
                    contact=contact_cfg,
                    form_data=form_data,
                    errors={},
                    banner_error="Your submission could not be accepted.",
                    success_info=None,
                    captcha_enabled=Config.CAPTCHA_ENABLED,
                    captcha_site_key=Config.CAPTCHA_SITE_KEY,
                ),
                400,
            )

        form_data = {
            "full_name": (request.form.get("full_name") or "").strip(),
            "email": (request.form.get("email") or "").strip().lower(),
            "phone": (request.form.get("phone") or "").strip(),
            "organisation": (request.form.get("organisation") or "").strip(),
            "interest": (request.form.get("interest") or "").strip(),
            "message": (request.form.get("message") or "").strip(),
            "consent": (request.form.get("consent") or "").lower() in ("on", "true", "yes", "1"),
        }

        allowed, retry_after = check_rate_limit("contact_submit", limit=5, window_seconds=3600)
        if not allowed:
            banner_error = (
                f"Too many messages submitted from this network. Please retry after {retry_after} seconds."
            )
            return (
                render_template(
                    "contact.html",
                    contact=contact_cfg,
                    form_data=form_data,
                    errors={},
                    banner_error=banner_error,
                    success_info=None,
                    captcha_enabled=Config.CAPTCHA_ENABLED,
                    captcha_site_key=Config.CAPTCHA_SITE_KEY,
                ),
                429,
            )

        if Config.CAPTCHA_ENABLED:
            token = get_captcha_token_from_request()
            ok, cap_err = verify_captcha(token)
            if not ok:
                errors["captcha"] = cap_err or "Verification failed. Please try again."

        if len(form_data["full_name"]) < 2 or len(form_data["full_name"]) > 120:
            errors["full_name"] = "Enter your full name (2 to 120 characters)."

        if not _CONTACT_EMAIL_RE.match(form_data["email"]) or len(form_data["email"]) > 180:
            errors["email"] = "Enter a valid email address."

        if form_data["phone"]:
            digits = re.sub(r"\D", "", form_data["phone"])
            if len(digits) < 8 or len(digits) > 15:
                errors["phone"] = "Enter a valid contact number (8 to 15 digits) or leave blank."

        if len(form_data["organisation"]) > 180:
            errors["organisation"] = "Organisation or institution name must be 180 characters or fewer."

        if form_data["interest"] not in valid_interests:
            errors["interest"] = "Select a valid inquiry category."

        max_len = int(contact_cfg.get("form", {}).get("message_max_length", 1500))
        msg_text = form_data["message"]
        if len(msg_text) < 15:
            errors["message"] = "Please provide a brief description (at least 15 characters)."
        elif len(msg_text) > max_len:
            errors["message"] = f"Message must not exceed {max_len} characters."
        else:
            stripped_urls = _URL_ONLY_RE.sub("", msg_text)
            if len(re.sub(r"[^A-Za-z0-9]", "", stripped_urls)) < 5:
                errors["message"] = "Please describe your inquiry in text rather than links only."

        if not form_data["consent"]:
            errors["consent"] = "Please confirm consent so we can respond to your inquiry."

        if errors:
            http_status = 400
            banner_error = "Please check the highlighted fields below."
        else:
            routed_to = resolve_contact_destination(form_data["interest"])
            date_tag = datetime.now(timezone.utc).strftime("%Y%m%d")
            ref_code = f"CNT-{date_tag}-{secrets.token_hex(3).upper()}"
            db = get_session()
            try:
                contact_msg = ContactMessage(
                    reference_code=ref_code,
                    full_name=form_data["full_name"],
                    email=form_data["email"],
                    phone=form_data["phone"] or None,
                    organisation=form_data["organisation"] or None,
                    interest=form_data["interest"],
                    message=msg_text,
                    routed_to=routed_to,
                    consent_given=True,
                    email_delivery_status="pending",
                    status="New",
                    ip_address=get_client_ip(),
                )
                db.add(contact_msg)
                db.flush()
                notif_status, _ = send_contact_emails(db, contact_msg)
                db.commit()
                success_info = {
                    "reference_code": ref_code,
                    "routed_to": routed_to,
                    "email_delivery_status": notif_status,
                }
                form_data = {
                    "full_name": "",
                    "email": "",
                    "phone": "",
                    "organisation": "",
                    "interest": valid_interests[0] if valid_interests else "General Enquiry",
                    "message": "",
                    "consent": False,
                }
            finally:
                db.close()

    return (
        render_template(
            "contact.html",
            contact=contact_cfg,
            form_data=form_data,
            errors=errors,
            banner_error=banner_error,
            success_info=success_info,
            captcha_enabled=Config.CAPTCHA_ENABLED,
            captcha_site_key=Config.CAPTCHA_SITE_KEY,
        ),
        http_status,
    )


# ---------------------------------------------------------------------------
# Multi-Step Registration Form + Save/Resume + OTP + Coupons
# ---------------------------------------------------------------------------

@public_bp.route("/register/<category>", methods=["GET", "POST"])
def register(category):
    """Multi-step category registration form with server-side validation, drafts, and fee snapshot."""
    if category not in CATEGORIES:
        abort(404)

    category_info = CATEGORIES[category]
    theme = get_category_theme(category)
    junior_fee_map = get_junior_fee_map() if category == "junior" else {}
    programme_config = None if category == "junior" else get_programme_config(category)

    template_ctx = {
        "category": category,
        "category_info": category_info,
        "theme": theme,
        "programme_config": programme_config,
        "junior_fee_map": junior_fee_map,
        "tech_interests": TECH_INTERESTS,
        "guardian_relationships": GUARDIAN_RELATIONSHIPS,
        "batch_modes": BATCH_MODES,
        "referral_sources": REFERRAL_SOURCES,
        "industry_sectors": INDUSTRY_SECTORS,
        "gst_rate": Config.GST_RATE_PERCENT,
        "gst_treatment": Config.GST_TREATMENT,
        "college_id_required": Config.COLLEGE_ID_UPLOAD_REQUIRED,
        "parent_otp_required": Config.PARENT_OTP_REQUIRED,
        "captcha_enabled": Config.CAPTCHA_ENABLED,
        "captcha_provider": Config.CAPTCHA_PROVIDER,
        "captcha_site_key": Config.CAPTCHA_SITE_KEY,
    }

    if request.method == "GET":
        default_values = {"country": "India"} if category == "junior" else {}
        draft_token = (request.args.get("draft") or "").strip()
        initial_step = 1
        if draft_token:
            session = get_session()
            try:
                draft = session.get(RegistrationDraft, draft_token)
                if draft and draft.category == category:
                    loaded = json.loads(draft.draft_data)
                    default_values.update(loaded)
                    initial_step = max(1, min(3, draft.current_step))
            finally:
                session.close()

        return render_template(
            "register.html",
            values=default_values,
            errors={},
            draft_token=draft_token,
            initial_step=initial_step,
            **template_ctx,
        )

    # 1. Rate limiting
    allowed, _ = check_rate_limit(
        "register", Config.RATE_LIMIT_REGISTRATIONS_PER_HOUR, 3600
    )
    if not allowed:
        return (
            render_template(
                "register.html",
                values=request.form.to_dict(flat=True),
                errors={"_form": "Too many registration attempts. Please try again later."},
                draft_token="",
                initial_step=1,
                **template_ctx,
            ),
            429,
        )

    # 2. CAPTCHA verification
    captcha_ok, captcha_err = verify_captcha(get_captcha_token_from_request())
    if not captcha_ok:
        return (
            render_template(
                "register.html",
                values=request.form.to_dict(flat=True),
                errors={"_form": captcha_err},
                draft_token="",
                initial_step=3,
                **template_ctx,
            ),
            400,
        )

    # 3. Server-side Pydantic validation
    record, values, errors = validate_registration_payload(category, request.form)

    session = get_session()
    try:
        # 4. Junior parent mobile OTP verification check (when enabled)
        if category == "junior" and Config.PARENT_OTP_REQUIRED and "parent_mobile" not in errors:
            parent_mobile = values.get("parent_mobile", "")
            if not is_otp_verified(session, purpose="parent_mobile", identifier=parent_mobile):
                errors["parent_mobile"] = "Please verify parent/guardian mobile number via OTP."

        # 5. College ID card upload validation
        doc_meta = None
        if category == "college":
            id_file = request.files.get("id_card_file")
            if Config.COLLEGE_ID_UPLOAD_REQUIRED and (not id_file or not id_file.filename):
                errors["id_card_file"] = "College ID card upload is required."
            elif id_file and id_file.filename:
                doc_meta, doc_err = validate_and_save_document(
                    id_file, registration_id="PENDING", doc_type="college_id_card"
                )
                if doc_err:
                    errors["id_card_file"] = doc_err

        # 6. Validate coupon if supplied
        selected_programme = get_programme_config(category, record["student_class"] if record else None)
        fee_summary = None
        if selected_programme and not errors:
            fee_summary = calculate_fee_summary(
                session,
                base_fee=selected_programme["fee"],
                category=category,
                coupon_code=values.get("coupon_code"),
            )
            if fee_summary["coupon_error"]:
                errors["coupon_code"] = fee_summary["coupon_error"]

        if errors:
            return (
                render_template(
                    "register.html",
                    values=values,
                    errors=errors,
                    draft_token=(request.form.get("draft_token") or ""),
                    initial_step=1,
                    **template_ctx,
                ),
                400,
            )

        if not selected_programme:
            abort(500, description="Programme configuration not found in database.")

        record["form_data"]["duration"] = selected_programme["duration"]
        record["form_data"]["fee_breakdown"] = fee_summary
        now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        consent_version = "v1.0"

        registration_id = generate_registration_id(session, category)

        # Increment coupon usage if applied
        if fee_summary["coupon_code"]:
            coupon = (
                session.query(Coupon)
                .filter(Coupon.code == fee_summary["coupon_code"])
                .first()
            )
            if coupon:
                coupon.used_count += 1

        reg = Registration(
            registration_id=registration_id,
            category=category,
            programme=selected_programme["programme"],
            fee=fee_summary["total_payable"],
            base_fee=fee_summary["base_fee"],
            discount_amount=fee_summary["discount_amount"],
            coupon_code=fee_summary["coupon_code"],
            gst_rate=fee_summary["gst_rate"],
            gst_amount=fee_summary["gst_amount"],
            gst_treatment=fee_summary["gst_treatment"],
            refund_policy_accepted=True,
            full_name=record["full_name"],
            dob=record["dob"],
            age=record["age"],
            email=record["email"],
            mobile=record["mobile"],
            form_data=json.dumps(record["form_data"]),
            consent_version=consent_version,
            consent_timestamp=now_utc,
            payment_status="Payment Pending",
            enrolment_status="Submitted",
            created_at=now_utc,
        )
        session.add(reg)

        if doc_meta:
            session.add(
                RegistrationDocument(
                    registration_id=registration_id,
                    doc_type=doc_meta["doc_type"],
                    original_filename=doc_meta["original_filename"],
                    stored_path=doc_meta["stored_path"],
                    mime_type=doc_meta["mime_type"],
                    size_bytes=doc_meta["size_bytes"],
                )
            )

        # Remove draft if submitted from saved draft
        draft_token = (request.form.get("draft_token") or "").strip()
        if draft_token:
            draft = session.get(RegistrationDraft, draft_token)
            if draft:
                session.delete(draft)

        # Send privacy-safe confirmation email
        send_registration_email(session, reg, template_name="registration_received")
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()

    return redirect(url_for("public.payment", registration_id=registration_id))


@public_bp.route("/api/otp/send", methods=["POST"])
def send_mobile_otp():
    """Send 6-digit OTP to verify Junior parent/guardian mobile."""
    allowed, _ = check_rate_limit("otp_send", Config.RATE_LIMIT_OTP_PER_HOUR, 3600)
    if not allowed:
        return jsonify({"error": "Too many OTP requests. Please wait before trying again."}), 429

    data = request.get_json(silent=True) or {}
    mobile = (data.get("mobile") or "").strip()
    if len(mobile) != 10 or not mobile.isdigit() or mobile[0] not in "6789":
        return jsonify({"error": "Enter a valid 10-digit Indian mobile number."}), 400

    session = get_session()
    try:
        res = send_otp(
            session,
            purpose="parent_mobile",
            identifier=mobile,
            target_contact=mobile,
        )
        return jsonify(res), 200
    finally:
        session.close()


@public_bp.route("/api/otp/verify", methods=["POST"])
def verify_mobile_otp():
    """Verify 6-digit OTP for Junior parent/guardian mobile."""
    data = request.get_json(silent=True) or {}
    mobile = (data.get("mobile") or "").strip()
    code = (data.get("code") or "").strip()
    session = get_session()
    try:
        ok, msg = verify_otp(
            session, purpose="parent_mobile", identifier=mobile, code=code
        )
        return jsonify({"verified": ok, "message": msg}), (200 if ok else 400)
    finally:
        session.close()


@public_bp.route("/api/coupons/validate", methods=["POST"])
def validate_coupon_api():
    """Compute live fee breakdown with coupon discount and GST."""
    data = request.get_json(silent=True) or {}
    category = (data.get("category") or "").strip()
    student_class = data.get("student_class")
    coupon_code = (data.get("coupon_code") or "").strip()

    if category not in CATEGORIES:
        return jsonify({"error": "Invalid category."}), 400

    prog = get_programme_config(category, student_class)
    if not prog:
        return jsonify({"error": "Programme fee not found."}), 404

    session = get_session()
    try:
        summary = calculate_fee_summary(
            session,
            base_fee=prog["fee"],
            category=category,
            coupon_code=coupon_code,
        )
        status_code = 400 if summary["coupon_error"] else 200
        return jsonify(summary), status_code
    finally:
        session.close()


@public_bp.route("/api/drafts/save", methods=["POST"])
def save_draft_api():
    """Save multi-step registration progress on the server and return a resume link."""
    data = request.get_json(silent=True) or {}
    category = (data.get("category") or "").strip()
    if category not in CATEGORIES:
        return jsonify({"error": "Invalid category."}), 400

    draft_token = (data.get("draft_token") or "").strip() or secrets.token_urlsafe(16)
    current_step = int(data.get("current_step") or 1)
    draft_fields = data.get("fields") or {}

    session = get_session()
    try:
        draft = session.get(RegistrationDraft, draft_token)
        if draft:
            draft.current_step = current_step
            draft.draft_data = json.dumps(draft_fields)
        else:
            session.add(
                RegistrationDraft(
                    draft_token=draft_token,
                    category=category,
                    current_step=current_step,
                    draft_data=json.dumps(draft_fields),
                )
            )
        session.commit()
    finally:
        session.close()

    resume_url = url_for(
        "public.register", category=category, draft=draft_token, _external=True
    )
    return jsonify({"draft_token": draft_token, "resume_url": resume_url}), 200


# ---------------------------------------------------------------------------
# Payment & Confirmation
# ---------------------------------------------------------------------------

@public_bp.route("/payment/<registration_id>", methods=["GET"])
def payment(registration_id):
    """Payment checkout page (Paid status set ONLY via signed webhook or HMAC verify)."""
    session = get_session()
    try:
        reg = (
            session.query(Registration)
            .filter(Registration.registration_id == registration_id)
            .first()
        )
        if not reg:
            abort(404)

        latest_order = (
            session.query(PaymentOrder)
            .filter(PaymentOrder.registration_id == registration_id)
            .order_by(PaymentOrder.id.desc())
            .first()
        )
        registration = {
            "registration_id": reg.registration_id,
            "full_name": reg.full_name,
            "category": reg.category,
            "programme": reg.programme,
            "fee": reg.fee,
            "base_fee": reg.base_fee or reg.fee,
            "discount_amount": reg.discount_amount or 0,
            "coupon_code": reg.coupon_code,
            "gst_rate": reg.gst_rate,
            "gst_amount": reg.gst_amount or 0,
            "gst_treatment": reg.gst_treatment or "inclusive",
            "email": reg.email,
            "mobile": reg.mobile,
            "payment_status": reg.payment_status,
            "enrolment_status": reg.enrolment_status,
            "latest_order_id": latest_order.gateway_order_id if latest_order else None,
        }
    finally:
        session.close()

    category_title = CATEGORIES.get(registration["category"], {}).get(
        "title", registration["category"]
    )
    gateway_configured = bool(Config.RAZORPAY_KEY_ID and Config.RAZORPAY_KEY_SECRET)
    return render_template(
        "payment.html",
        registration=registration,
        category_title=category_title,
        theme=get_category_theme(registration["category"]),
        gateway_configured=gateway_configured,
        razorpay_key_id=Config.RAZORPAY_KEY_ID,
    )


@public_bp.route("/api/payments/create-order", methods=["POST"])
def create_payment_order_api():
    """Create a Razorpay order server-side (rate-limited, bot-protected)."""
    allowed, _ = check_rate_limit(
        "payment_order", Config.RATE_LIMIT_PAYMENT_ORDERS_PER_HOUR, 3600
    )
    if not allowed:
        return jsonify({"error": "Too many payment order requests. Try again later."}), 429

    captcha_ok, captcha_err = verify_captcha(get_captcha_token_from_request())
    if not captcha_ok:
        return jsonify({"error": captcha_err}), 400

    data = request.get_json(silent=True) or request.form
    registration_id = (data.get("registration_id") or "").strip()
    if not registration_id:
        return jsonify({"error": "registration_id is required."}), 400

    session = get_session()
    try:
        reg = (
            session.query(Registration)
            .filter(Registration.registration_id == registration_id)
            .first()
        )
        if not reg:
            return jsonify({"error": "Registration not found."}), 404
        if reg.payment_status == "Paid":
            return jsonify({"error": "Registration is already Paid."}), 400

        order_data, err = create_razorpay_order(session, reg)
        if err:
            return jsonify({"error": err}), 400
        return jsonify(order_data), 201
    finally:
        session.close()


@public_bp.route("/api/payments/verify", methods=["POST"])
def verify_payment_api():
    """Verify Razorpay Checkout callback using server-side HMAC-SHA256 signature."""
    data = request.get_json(silent=True) or request.form
    order_id = (data.get("razorpay_order_id") or "").strip()
    payment_id = (data.get("razorpay_payment_id") or "").strip()
    signature = (data.get("razorpay_signature") or "").strip()

    if not verify_checkout_hmac(order_id, payment_id, signature):
        return jsonify({"error": "Invalid Razorpay payment signature."}), 400

    session = get_session()
    try:
        ok, msg = mark_order_paid_from_verification(
            session,
            order_id=order_id,
            payment_id=payment_id,
            source="razorpay-checkout-verify",
        )
        if not ok:
            session.rollback()
            return jsonify({"error": msg}), 400
        session.commit()
        return jsonify({"status": "Paid", "message": msg}), 200
    finally:
        session.close()


@public_bp.route("/api/webhooks/razorpay", methods=["POST"])
def razorpay_webhook():
    """Signed, idempotent Razorpay webhook receiver."""
    raw_body = request.get_data()
    signature = request.headers.get("X-Razorpay-Signature", "")
    event_id_header = request.headers.get("X-Razorpay-Event-Id")

    session = get_session()
    try:
        status_code, payload = process_webhook_event(
            session,
            raw_body=raw_body,
            signature=signature,
            event_id_header=event_id_header,
        )
        return jsonify(payload), status_code
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


@public_bp.route("/confirmation/<registration_id>")
def confirmation(registration_id):
    """Registration Confirmation page with next steps and receipt link."""
    session = get_session()
    try:
        reg = (
            session.query(Registration)
            .filter(Registration.registration_id == registration_id)
            .first()
        )
        if not reg:
            abort(404)
        registration = {
            "registration_id": reg.registration_id,
            "full_name": reg.full_name,
            "category": reg.category,
            "programme": reg.programme,
            "fee": reg.fee,
            "base_fee": reg.base_fee or reg.fee,
            "discount_amount": reg.discount_amount or 0,
            "coupon_code": reg.coupon_code,
            "gst_rate": reg.gst_rate,
            "gst_amount": reg.gst_amount or 0,
            "gst_treatment": reg.gst_treatment or "inclusive",
            "receipt_number": reg.receipt_number,
            "payment_status": reg.payment_status,
            "enrolment_status": reg.enrolment_status,
        }
    finally:
        session.close()

    category_title = CATEGORIES.get(registration["category"], {}).get(
        "title", registration["category"]
    )
    return render_template(
        "confirmation.html",
        registration=registration,
        category_title=category_title,
        theme=get_category_theme(registration["category"]),
    )


# ---------------------------------------------------------------------------
# Track My Registration (ID + OTP) & Receipt Download
# ---------------------------------------------------------------------------

@public_bp.route("/track")
def track_registration_page():
    """Public 'Track my registration' portal using Registration ID + OTP."""
    reg_id = (request.args.get("registration_id") or "").strip().upper()
    tracked_reg = None
    tracked_theme = None

    if reg_id and flask_session.get("tracked_registration_id") == reg_id:
        session = get_session()
        try:
            reg = (
                session.query(Registration)
                .filter(Registration.registration_id == reg_id)
                .first()
            )
            if reg:
                tracked_theme = get_category_theme(reg.category)
                tracked_reg = {
                    "registration_id": reg.registration_id,
                    "full_name": reg.full_name,
                    "category": reg.category,
                    "category_title": CATEGORIES.get(reg.category, {}).get("title", reg.category),
                    "programme": reg.programme,
                    "fee": reg.fee,
                    "payment_status": reg.payment_status,
                    "enrolment_status": reg.enrolment_status,
                    "receipt_number": reg.receipt_number,
                    "created_at": reg.created_at,
                }
        finally:
            session.close()

    return render_template(
        "track.html",
        prefill_id=reg_id,
        tracked_reg=tracked_reg,
        theme=tracked_theme,
    )


@public_bp.route("/api/track/send-otp", methods=["POST"])
def track_send_otp():
    """Send OTP to registered mobile/email for a given Registration ID."""
    allowed, _ = check_rate_limit("track_otp", Config.RATE_LIMIT_OTP_PER_HOUR, 3600)
    if not allowed:
        return jsonify({"error": "Too many OTP requests. Please try again later."}), 429

    data = request.get_json(silent=True) or {}
    reg_id = (data.get("registration_id") or "").strip().upper()
    if not reg_id:
        return jsonify({"error": "Registration ID is required."}), 400

    session = get_session()
    try:
        reg = (
            session.query(Registration)
            .filter(Registration.registration_id == reg_id)
            .first()
        )
        if not reg:
            return jsonify({"error": "Registration ID not found."}), 404

        res = send_otp(
            session,
            purpose="track_registration",
            identifier=reg_id,
            target_contact=reg.mobile,
        )
        masked_mobile = f"******{reg.mobile[-4:]}" if len(reg.mobile) >= 4 else "registered contact"
        res["masked_contact"] = masked_mobile
        return jsonify(res), 200
    finally:
        session.close()


@public_bp.route("/api/track/verify", methods=["POST"])
def track_verify_otp():
    """Verify OTP and unlock status + receipt download for that Registration ID in session."""
    data = request.get_json(silent=True) or {}
    reg_id = (data.get("registration_id") or "").strip().upper()
    code = (data.get("code") or "").strip()

    session = get_session()
    try:
        ok, msg = verify_otp(
            session, purpose="track_registration", identifier=reg_id, code=code
        )
        if not ok:
            return jsonify({"verified": False, "error": msg}), 400

        flask_session["tracked_registration_id"] = reg_id
        return jsonify({"verified": True, "registration_id": reg_id}), 200
    finally:
        session.close()


@public_bp.route("/track/receipt/<registration_id>")
def download_receipt(registration_id):
    """Printable/downloadable payment receipt (requires verified /track OTP session)."""
    reg_id = registration_id.strip().upper()
    if flask_session.get("tracked_registration_id") != reg_id:
        return redirect(url_for("public.track_registration_page", registration_id=reg_id))

    session = get_session()
    try:
        reg = (
            session.query(Registration)
            .filter(Registration.registration_id == reg_id)
            .first()
        )
        if not reg or reg.payment_status != "Paid":
            abort(404)
        receipt_data = {
            "registration_id": reg.registration_id,
            "receipt_number": reg.receipt_number or f"RCPT-{reg.registration_id}",
            "full_name": reg.full_name,
            "category_title": CATEGORIES.get(reg.category, {}).get("title", reg.category),
            "programme": reg.programme,
            "base_fee": reg.base_fee or reg.fee,
            "discount_amount": reg.discount_amount or 0,
            "coupon_code": reg.coupon_code,
            "gst_rate": reg.gst_rate,
            "gst_amount": reg.gst_amount or 0,
            "gst_treatment": reg.gst_treatment or "inclusive",
            "fee": reg.fee,
            "payment_status": reg.payment_status,
            "created_at": reg.created_at,
        }
    finally:
        session.close()

    return render_template("receipt.html", receipt=receipt_data)


# ---------------------------------------------------------------------------
# Automated Payment Reminder Cron Endpoint
# ---------------------------------------------------------------------------

@public_bp.route("/api/cron/payment-reminders", methods=["POST"])
def cron_payment_reminders():
    """Trigger configured 1h / 24h / 72h payment reminders (secured via CRON_SECRET)."""
    auth_header = request.headers.get("Authorization", "")
    cron_header = request.headers.get("X-Cron-Secret", "")
    token = (
        auth_header[len("Bearer ") :].strip()
        if auth_header.startswith("Bearer ")
        else cron_header.strip()
    )
    if not Config.CRON_SECRET or token != Config.CRON_SECRET:
        return jsonify({"error": "Unauthorized cron trigger."}), 401

    session = get_session()
    try:
        sent = dispatch_payment_reminders(session)
        return jsonify({"dispatched": len(sent), "items": sent}), 200
    finally:
        session.close()
