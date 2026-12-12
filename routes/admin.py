"""
Protected Admin App Shell, authentication, TOTP MFA, RBAC, and all 8 Phase 3 dashboards:
  1. Overview (KPIs & charts)
  2. Registrations (pagination, sorting, multi-filter, bulk actions)
  3. Registration Detail (duplicate banner, notes, documents, timeline, audit history)
  4. Finance (orders, reconciliation, waivers, refunds, exports)
  5. Batches / Cohorts (capacity, waitlist promotion, roster export)
  6. Programme & Fee Configuration (versioned pricing, coupons, refund policy)
  7. Communications (templates & delivery logs)
  8. Audit Log Viewer (Super Admin only)
"""

import json
import os
from datetime import datetime, timezone
from flask import (
    Blueprint,
    Response,
    abort,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    session as flask_session,
    url_for,
)
from sqlalchemy import func
from werkzeug.security import check_password_hash, generate_password_hash

from config import Config
from db import get_session
from models import (
    AuditLog,
    Batch,
    ContactMessage,
    Coupon,
    EmailLog,
    EmailTemplate,
    PaymentOrder,
    PolicySetting,
    Programme,
    RefundRequest,
    Registration,
    RegistrationDocument,
    RegistrationNote,
    StaffUser,
    Waiver,
)
from routes.public import CATEGORIES
from schemas.registration import BATCH_MODES
from services.analytics_service import compute_overview_analytics
from services.audit_service import record_audit
from services.auth_service import (
    ALL_ROLES,
    PRIVILEGED_MFA_ROLES,
    ROLE_COORDINATOR,
    ROLE_FINANCE,
    ROLE_SUPER_ADMIN,
    ROLE_VIEWER,
    build_totp_uri,
    generate_totp_secret,
    get_current_staff_user,
    has_permission,
    require_permission,
    sanitize_registration_for_role,
    verify_totp_code,
)
from services.batch_service import get_batch_occupancy, promote_waitlist_for_batch
from services.email_service import send_registration_email
from services.export_service import (
    build_export_rows,
    render_csv_bytes,
    render_xlsx_bytes,
)
from services.rate_limit import check_rate_limit
from services.status_machine import (
    ENROLMENT_STATUSES,
    PAYMENT_STATUSES,
    validate_enrolment_transition,
    validate_payment_transition,
)

admin_bp = Blueprint("admin", __name__)


def _serialize_registration(reg: Registration, role: str, payment_orders=None, batch_map=None) -> dict:
    try:
        parsed_form = json.loads(reg.form_data)
    except (ValueError, TypeError):
        parsed_form = {}

    batch_obj = (batch_map or {}).get(reg.batch_id)
    item = {
        "registration_id": reg.registration_id,
        "category": reg.category,
        "category_title": CATEGORIES.get(reg.category, {}).get("title", reg.category),
        "programme": reg.programme,
        "fee": reg.fee,
        "base_fee": reg.base_fee or reg.fee,
        "discount_amount": reg.discount_amount or 0,
        "gst_amount": reg.gst_amount or 0,
        "receipt_number": reg.receipt_number,
        "full_name": reg.full_name,
        "dob": reg.dob,
        "age": reg.age,
        "email": reg.email,
        "mobile": reg.mobile,
        "state": (parsed_form.get("state") or ""),
        "batch_id": reg.batch_id,
        "batch_code": batch_obj.code if batch_obj else "",
        "parsed_form_data": parsed_form,
        "consent_version": reg.consent_version,
        "consent_timestamp": reg.consent_timestamp,
        "payment_status": reg.payment_status,
        "enrolment_status": reg.enrolment_status,
        "waiver_id": reg.waiver_id,
        "created_at": reg.created_at,
    }
    if payment_orders is not None:
        item["payment_orders"] = [
            {
                "id": po.id,
                "gateway_order_id": po.gateway_order_id,
                "gateway_payment_id": po.gateway_payment_id,
                "amount_paise": po.amount_paise,
                "status": po.status,
                "reconciled": po.reconciled,
                "settlement_status": po.settlement_status,
            }
            for po in payment_orders
        ]
    return sanitize_registration_for_role(item, role)


def _require_authenticated_staff():
    user = get_current_staff_user()
    if not user:
        return None
    if user.role in PRIVILEGED_MFA_ROLES and not flask_session.get("mfa_verified"):
        return None
    return user


# ---------------------------------------------------------------------------
# Authentication & TOTP MFA
# ---------------------------------------------------------------------------

@admin_bp.route("/admin/login", methods=["GET", "POST"])
def login():
    """Staff-only login endpoint with rate limiting and audit logging."""
    user = _require_authenticated_staff()
    if user:
        return redirect(url_for("admin.dashboard"))

    if request.method == "GET":
        return render_template("admin_login.html", error=None)

    allowed, _ = check_rate_limit("admin_login", Config.RATE_LIMIT_LOGINS_PER_15M, 900)
    if not allowed:
        return (
            render_template(
                "admin_login.html",
                error="Too many login attempts. Please wait 15 minutes.",
            ),
            429,
        )

    email = (request.form.get("email") or "").strip().lower()
    password = request.form.get("password") or ""

    session = get_session()
    try:
        staff = session.query(StaffUser).filter(StaffUser.email == email).first()
        if not staff or not staff.is_active or not check_password_hash(staff.password_hash, password):
            record_audit(
                session,
                actor_id=staff.id if staff else None,
                actor_email=email or "unknown",
                actor_role=staff.role if staff else "Unknown",
                action="login_failed",
                record_type="staff_user",
                record_id=staff.id if staff else email,
            )
            session.commit()
            return render_template("admin_login.html", error="Invalid email or password."), 401

        flask_session.clear()

        if staff.role in PRIVILEGED_MFA_ROLES or staff.mfa_enabled:
            if not staff.mfa_enabled:
                if not staff.totp_secret:
                    staff.totp_secret = generate_totp_secret()
                flask_session["pending_mfa_user_id"] = staff.id
                flask_session["mfa_setup_required"] = True
                record_audit(
                    session,
                    actor_id=staff.id,
                    actor_email=staff.email,
                    actor_role=staff.role,
                    action="login_password_ok_mfa_setup_required",
                    record_type="staff_user",
                    record_id=staff.id,
                )
                session.commit()
                return redirect(url_for("admin.mfa_setup"))

            flask_session["pending_mfa_user_id"] = staff.id
            record_audit(
                session,
                actor_id=staff.id,
                actor_email=staff.email,
                actor_role=staff.role,
                action="login_password_ok_mfa_pending",
                record_type="staff_user",
                record_id=staff.id,
            )
            session.commit()
            return redirect(url_for("admin.mfa_verify"))

        staff.last_login_at = datetime.now(timezone.utc)
        flask_session["staff_user_id"] = staff.id
        flask_session["mfa_verified"] = True
        record_audit(
            session,
            actor_id=staff.id,
            actor_email=staff.email,
            actor_role=staff.role,
            action="login_success",
            record_type="staff_user",
            record_id=staff.id,
        )
        session.commit()
        return redirect(url_for("admin.dashboard"))
    finally:
        session.close()


@admin_bp.route("/admin/mfa/setup", methods=["GET", "POST"])
def mfa_setup():
    pending_id = flask_session.get("pending_mfa_user_id")
    if not pending_id:
        return redirect(url_for("admin.login"))

    session = get_session()
    try:
        staff = session.get(StaffUser, pending_id)
        if not staff or not staff.is_active:
            flask_session.clear()
            return redirect(url_for("admin.login"))

        if not staff.totp_secret:
            staff.totp_secret = generate_totp_secret()
            session.commit()

        otp_uri = build_totp_uri(staff.email, staff.totp_secret)
        if request.method == "GET":
            return render_template(
                "admin_mfa.html",
                mode="setup",
                staff=staff,
                totp_secret=staff.totp_secret,
                otp_uri=otp_uri,
                error=None,
            )

        code = request.form.get("code") or ""
        if not verify_totp_code(staff.totp_secret, code):
            record_audit(
                session,
                actor_id=staff.id,
                actor_email=staff.email,
                actor_role=staff.role,
                action="mfa_setup_failed",
                record_type="staff_user",
                record_id=staff.id,
            )
            session.commit()
            return (
                render_template(
                    "admin_mfa.html",
                    mode="setup",
                    staff=staff,
                    totp_secret=staff.totp_secret,
                    otp_uri=otp_uri,
                    error="Invalid authenticator code. Please try again.",
                ),
                401,
            )

        staff.mfa_enabled = True
        staff.last_login_at = datetime.now(timezone.utc)
        flask_session.pop("pending_mfa_user_id", None)
        flask_session.pop("mfa_setup_required", None)
        flask_session["staff_user_id"] = staff.id
        flask_session["mfa_verified"] = True
        record_audit(
            session,
            actor_id=staff.id,
            actor_email=staff.email,
            actor_role=staff.role,
            action="mfa_enrolled_and_login",
            record_type="staff_user",
            record_id=staff.id,
        )
        session.commit()
        return redirect(url_for("admin.dashboard"))
    finally:
        session.close()


@admin_bp.route("/admin/mfa", methods=["GET", "POST"])
def mfa_verify():
    pending_id = flask_session.get("pending_mfa_user_id")
    if not pending_id:
        return redirect(url_for("admin.login"))

    session = get_session()
    try:
        staff = session.get(StaffUser, pending_id)
        if not staff or not staff.is_active:
            flask_session.clear()
            return redirect(url_for("admin.login"))

        if request.method == "GET":
            return render_template(
                "admin_mfa.html",
                mode="verify",
                staff=staff,
                totp_secret=None,
                otp_uri=None,
                error=None,
            )

        code = request.form.get("code") or ""
        if not verify_totp_code(staff.totp_secret, code):
            record_audit(
                session,
                actor_id=staff.id,
                actor_email=staff.email,
                actor_role=staff.role,
                action="mfa_failed",
                record_type="staff_user",
                record_id=staff.id,
            )
            session.commit()
            return (
                render_template(
                    "admin_mfa.html",
                    mode="verify",
                    staff=staff,
                    totp_secret=None,
                    otp_uri=None,
                    error="Invalid TOTP code. Please try again.",
                ),
                401,
            )

        staff.last_login_at = datetime.now(timezone.utc)
        flask_session.pop("pending_mfa_user_id", None)
        flask_session["staff_user_id"] = staff.id
        flask_session["mfa_verified"] = True
        record_audit(
            session,
            actor_id=staff.id,
            actor_email=staff.email,
            actor_role=staff.role,
            action="login_success",
            record_type="staff_user",
            record_id=staff.id,
        )
        session.commit()
        return redirect(url_for("admin.dashboard"))
    finally:
        session.close()


@admin_bp.route("/admin/logout", methods=["POST"])
def logout():
    user = get_current_staff_user()
    if user:
        session = get_session()
        try:
            record_audit(
                session,
                actor_id=user.id,
                actor_email=user.email,
                actor_role=user.role,
                action="logout",
                record_type="staff_user",
                record_id=user.id,
            )
            session.commit()
        finally:
            session.close()
    flask_session.clear()
    return redirect(url_for("admin.login"))


# ---------------------------------------------------------------------------
# 1. Overview Dashboard
# ---------------------------------------------------------------------------

@admin_bp.route("/admin/overview")
@require_permission("view_overview")
def overview():
    date_from = (request.args.get("date_from") or "").strip()
    date_to = (request.args.get("date_to") or "").strip()

    session = get_session()
    try:
        metrics = compute_overview_analytics(
            session, categories=CATEGORIES, date_from=date_from, date_to=date_to
        )
    finally:
        session.close()

    return render_template(
        "admin_overview.html",
        staff_user=g.staff_user,
        metrics=metrics,
        categories=CATEGORIES,
        active_nav="overview",
    )


# ---------------------------------------------------------------------------
# 2. Registrations Console (Pagination, Sorting, Multi-Filter, Bulk Actions)
# ---------------------------------------------------------------------------

def _query_filtered_registrations(session, args):
    category_filter = (args.get("category") or "").strip()
    programme_filter = (args.get("programme") or "").strip()
    batch_filter = (args.get("batch_id") or "").strip()
    state_filter = (args.get("state") or "").strip()
    payment_filter = (args.get("payment_status") or "").strip()
    enrolment_filter = (args.get("enrolment_status") or "").strip()
    date_from = (args.get("date_from") or "").strip()
    date_to = (args.get("date_to") or "").strip()
    search_query = (args.get("q") or "").strip()
    sort_by = (args.get("sort_by") or "id").strip()
    sort_dir = (args.get("sort_dir") or "desc").strip().lower()

    query = session.query(Registration)
    if category_filter:
        query = query.filter(Registration.category == category_filter)
    if programme_filter:
        query = query.filter(Registration.programme == programme_filter)
    if batch_filter.isdigit():
        query = query.filter(Registration.batch_id == int(batch_filter))
    if payment_filter:
        query = query.filter(Registration.payment_status == payment_filter)
    if enrolment_filter:
        query = query.filter(Registration.enrolment_status == enrolment_filter)
    if date_from:
        query = query.filter(Registration.created_at >= f"{date_from} 00:00:00")
    if date_to:
        query = query.filter(Registration.created_at <= f"{date_to} 23:59:59")
    if search_query:
        term = f"%{search_query.lower()}%"
        query = query.filter(
            func.lower(Registration.full_name).like(term)
            | func.lower(Registration.registration_id).like(term)
            | func.lower(Registration.email).like(term)
            | func.lower(Registration.mobile).like(term)
        )

    sort_col_map = {
        "id": Registration.id,
        "registration_id": Registration.registration_id,
        "full_name": Registration.full_name,
        "fee": Registration.fee,
        "payment_status": Registration.payment_status,
        "enrolment_status": Registration.enrolment_status,
        "created_at": Registration.created_at,
    }
    col = sort_col_map.get(sort_by, Registration.id)
    query = query.order_by(col.asc() if sort_dir == "asc" else col.desc())

    rows = query.all()
    if state_filter:
        state_lower = state_filter.lower()
        filtered = []
        for r in rows:
            try:
                fd = json.loads(r.form_data or "{}")
            except Exception:
                fd = {}
            if (fd.get("state") or "").strip().lower() == state_lower:
                filtered.append(r)
        rows = filtered

    filters = {
        "category": category_filter,
        "programme": programme_filter,
        "batch_id": batch_filter,
        "state": state_filter,
        "payment_status": payment_filter,
        "enrolment_status": enrolment_filter,
        "date_from": date_from,
        "date_to": date_to,
        "q": search_query,
        "sort_by": sort_by,
        "sort_dir": sort_dir,
    }
    return rows, filters


@admin_bp.route("/admin")
def dashboard():
    """Protected /admin entry point: routes Viewer/Finance to their views or renders Registrations."""
    user = _require_authenticated_staff()
    if not user:
        return render_template("admin_unauthorized.html"), 401

    if user.role == ROLE_VIEWER:
        return redirect(url_for("admin.overview"))
    if user.role == ROLE_FINANCE:
        return redirect(url_for("admin.finance_dashboard"))

    page = max(1, int(request.args.get("page") or 1))
    per_page = 15

    session = get_session()
    try:
        all_rows, filters = _query_filtered_registrations(session, request.args)
        total_count = len(all_rows)
        total_pages = max(1, (total_count + per_page - 1) // per_page)
        page = min(page, total_pages)
        page_rows = all_rows[(page - 1) * per_page : page * per_page]

        batches = session.query(Batch).filter(Batch.is_active.is_(True)).order_by(Batch.id.desc()).all()
        batch_map = {b.id: b for b in batches}
        registrations = [
            _serialize_registration(r, user.role, batch_map=batch_map)
            for r in page_rows
        ]
    finally:
        session.close()

    return render_template(
        "admin.html",
        staff_user=user,
        registrations=registrations,
        batches=batches,
        categories=CATEGORIES,
        payment_statuses=PAYMENT_STATUSES,
        enrolment_statuses=ENROLMENT_STATUSES,
        filters=filters,
        page=page,
        total_pages=total_pages,
        total_count=total_count,
        can_export=has_permission(user.role, "export_data"),
        error=request.args.get("error"),
        message=request.args.get("message"),
        active_nav="registrations",
    )


@admin_bp.route("/admin/registrations/bulk", methods=["POST"])
@require_permission("update_enrolment_status")
def bulk_action():
    """Execute bulk confirm, assign batch, send email, or export selected registrations."""
    user = g.staff_user
    selected_ids = [rid.strip() for rid in request.form.getlist("selected_ids") if rid.strip()]
    action = (request.form.get("bulk_action") or "").strip()

    if not selected_ids:
        return redirect(url_for("admin.dashboard", error="Select at least one registration."))

    if action in ("export_csv", "export_xlsx"):
        if not has_permission(user.role, "export_data"):
            abort(403)
        fmt = "xlsx" if action == "export_xlsx" else "csv"
        return redirect(url_for("admin.export_data", scope="registrations", format=fmt, ids=",".join(selected_ids)))

    session = get_session()
    try:
        regs = (
            session.query(Registration)
            .filter(Registration.registration_id.in_(selected_ids))
            .all()
        )
        processed = 0
        skipped = 0

        if action == "confirm":
            for reg in regs:
                ok, _ = validate_enrolment_transition(
                    reg.enrolment_status,
                    "Confirmed",
                    payment_status=reg.payment_status,
                    has_waiver=(reg.waiver_id is not None),
                )
                if not ok:
                    skipped += 1
                    continue
                old_status = reg.enrolment_status
                reg.enrolment_status = "Confirmed"
                reg.updated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
                record_audit(
                    session,
                    actor_id=user.id,
                    actor_email=user.email,
                    actor_role=user.role,
                    action="status_change",
                    record_type="registration",
                    record_id=reg.registration_id,
                    old_value={"enrolment_status": old_status},
                    new_value={"enrolment_status": "Confirmed"},
                    reason="Bulk confirmation action",
                )
                processed += 1

        elif action == "assign_batch":
            batch_id = int(request.form.get("bulk_batch_id") or 0)
            batch = session.get(Batch, batch_id)
            if not batch:
                return redirect(url_for("admin.dashboard", error="Select a valid batch."))
            for reg in regs:
                old_batch = reg.batch_id
                reg.batch_id = batch.id
                record_audit(
                    session,
                    actor_id=user.id,
                    actor_email=user.email,
                    actor_role=user.role,
                    action="batch_assigned",
                    record_type="registration",
                    record_id=reg.registration_id,
                    old_value={"batch_id": old_batch},
                    new_value={"batch_id": batch.id, "batch_code": batch.code},
                    reason=f"Assigned to batch {batch.code}",
                )
                processed += 1

        elif action == "send_email":
            for reg in regs:
                tmpl = "payment_receipt" if reg.payment_status == "Paid" else "payment_reminder"
                send_registration_email(session, reg, template_name=tmpl)
                processed += 1

        session.commit()
    finally:
        session.close()

    msg = f"Bulk action '{action}' completed: {processed} updated"
    if skipped:
        msg += f", {skipped} skipped (payment/waiver or transition rule)."
    return redirect(url_for("admin.dashboard", message=msg))


# ---------------------------------------------------------------------------
# 3. Registration Detail (Full data, duplicates, documents, notes, audit timeline)
# ---------------------------------------------------------------------------

@admin_bp.route("/admin/registrations/<registration_id>")
@require_permission("view_registration_detail")
def registration_detail(registration_id):
    user = g.staff_user
    session = get_session()
    try:
        reg = (
            session.query(Registration)
            .filter(Registration.registration_id == registration_id)
            .first()
        )
        if not reg:
            abort(404)

        orders = (
            session.query(PaymentOrder)
            .filter(PaymentOrder.registration_id == registration_id)
            .order_by(PaymentOrder.id.desc())
            .all()
        )
        documents = (
            session.query(RegistrationDocument)
            .filter(RegistrationDocument.registration_id == registration_id)
            .all()
        )
        notes = (
            session.query(RegistrationNote)
            .filter(RegistrationNote.registration_id == registration_id)
            .order_by(RegistrationNote.id.desc())
            .all()
        )
        audits = (
            session.query(AuditLog)
            .filter(AuditLog.record_id == registration_id)
            .order_by(AuditLog.id.desc())
            .all()
        )
        batches = session.query(Batch).order_by(Batch.id.desc()).all()
        batch_map = {b.id: b for b in batches}

        # Likely duplicate detection (never auto-merges)
        duplicates = (
            session.query(Registration)
            .filter(
                Registration.registration_id != reg.registration_id,
                (Registration.email == reg.email) | (Registration.mobile == reg.mobile),
            )
            .all()
        )

        if reg.category == "junior":
            record_audit(
                session,
                actor_id=user.id,
                actor_email=user.email,
                actor_role=user.role,
                action="minor_record_view",
                record_type="registration",
                record_id=reg.registration_id,
            )
            session.commit()

        serialized = _serialize_registration(
            reg, user.role, payment_orders=orders, batch_map=batch_map
        )
    finally:
        session.close()

    return render_template(
        "admin_detail.html",
        staff_user=user,
        reg=serialized,
        documents=documents,
        notes=notes,
        audits=audits,
        duplicates=duplicates,
        batches=batches,
        enrolment_statuses=ENROLMENT_STATUSES,
        show_gateway=has_permission(user.role, "view_finance"),
        error=request.args.get("error"),
        message=request.args.get("message"),
        active_nav="registrations",
    )


@admin_bp.route("/admin/registrations/<registration_id>/notes", methods=["POST"])
@require_permission("update_enrolment_status")
def add_registration_note(registration_id):
    user = g.staff_user
    note_text = (request.form.get("note") or "").strip()
    if len(note_text) < 2:
        return redirect(url_for("admin.registration_detail", registration_id=registration_id, error="Note cannot be empty."))

    session = get_session()
    try:
        reg = session.query(Registration).filter(Registration.registration_id == registration_id).first()
        if not reg:
            abort(404)
        session.add(
            RegistrationNote(
                registration_id=registration_id,
                author_id=user.id,
                author_email=user.email,
                author_role=user.role,
                note=note_text,
            )
        )
        record_audit(
            session,
            actor_id=user.id,
            actor_email=user.email,
            actor_role=user.role,
            action="internal_note_added",
            record_type="registration",
            record_id=registration_id,
            new_value={"note": note_text[:120]},
        )
        session.commit()
    finally:
        session.close()

    return redirect(url_for("admin.registration_detail", registration_id=registration_id, message="Internal note saved."))


@admin_bp.route("/admin/documents/<int:doc_id>")
@require_permission("view_registration_detail")
def download_document(doc_id):
    user = g.staff_user
    session = get_session()
    try:
        doc = session.get(RegistrationDocument, doc_id)
        if not doc or not os.path.exists(doc.stored_path):
            abort(404)
        record_audit(
            session,
            actor_id=user.id,
            actor_email=user.email,
            actor_role=user.role,
            action="document_viewed",
            record_type="registration_document",
            record_id=doc.registration_id,
            new_value={"doc_id": doc_id, "filename": doc.original_filename},
        )
        session.commit()
        return send_file(doc.stored_path, mimetype=doc.mime_type, as_attachment=True, download_name=doc.original_filename)
    finally:
        session.close()


@admin_bp.route("/admin/update-status/<registration_id>", methods=["POST"])
@require_permission("update_enrolment_status")
def admin_update_status(registration_id):
    user = g.staff_user
    new_status = (request.form.get("enrolment_status") or "").strip()
    reason = (request.form.get("reason") or "").strip()
    next_url = request.form.get("next") or ""

    if len(reason) < 3:
        target = next_url or url_for("admin.dashboard", error="A reason (min 3 chars) is required for status changes.")
        return redirect(target)

    session = get_session()
    try:
        reg = (
            session.query(Registration)
            .filter(Registration.registration_id == registration_id)
            .first()
        )
        if not reg:
            abort(404)

        old_status = reg.enrolment_status
        ok, err = validate_enrolment_transition(
            old_status,
            new_status,
            payment_status=reg.payment_status,
            has_waiver=(reg.waiver_id is not None),
        )
        if not ok:
            if next_url:
                return redirect(url_for("admin.registration_detail", registration_id=registration_id, error=err))
            return redirect(
                url_for(
                    "admin.dashboard",
                    category=request.form.get("filter_category", ""),
                    payment_status=request.form.get("filter_payment_status", ""),
                    enrolment_status=request.form.get("filter_enrolment_status", ""),
                    q=request.form.get("filter_q", ""),
                    error=err,
                )
            )

        if old_status != new_status:
            reg.enrolment_status = new_status
            reg.updated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
            record_audit(
                session,
                actor_id=user.id,
                actor_email=user.email,
                actor_role=user.role,
                action="status_change",
                record_type="registration",
                record_id=reg.registration_id,
                old_value={"enrolment_status": old_status},
                new_value={"enrolment_status": new_status},
                reason=reason,
            )

            # Auto-promote waitlist if a Confirmed seat just opened in a batch
            if old_status == "Confirmed" and new_status in ("Cancelled", "Waitlisted") and reg.batch_id:
                promote_waitlist_for_batch(
                    session,
                    reg.batch_id,
                    actor_id=user.id,
                    actor_email=user.email,
                    actor_role=user.role,
                    force_manual=False,
                )
            session.commit()
    finally:
        session.close()

    if next_url:
        return redirect(url_for("admin.registration_detail", registration_id=registration_id, message=f"Updated status to {new_status}."))

    return redirect(
        url_for(
            "admin.dashboard",
            category=request.form.get("filter_category", ""),
            payment_status=request.form.get("filter_payment_status", ""),
            enrolment_status=request.form.get("filter_enrolment_status", ""),
            q=request.form.get("filter_q", ""),
        )
    )


# ---------------------------------------------------------------------------
# 4. Finance Dashboard (Orders, Reconciliation, Waivers, Refunds, Exports)
# ---------------------------------------------------------------------------

@admin_bp.route("/admin/finance")
@require_permission("view_finance")
def finance_dashboard():
    user = g.staff_user
    session = get_session()
    try:
        regs = session.query(Registration).order_by(Registration.id.desc()).all()
        waivers = session.query(Waiver).order_by(Waiver.id.desc()).all()
        refunds = session.query(RefundRequest).order_by(RefundRequest.id.desc()).all()
        waiver_map = {w.id: w for w in waivers}
        refund_by_reg = {}
        for rf in refunds:
            refund_by_reg.setdefault(rf.registration_id, []).append(rf)

        gross_collected = 0
        outstanding = 0
        refunded_total = 0

        rows = []
        for reg in regs:
            orders = (
                session.query(PaymentOrder)
                .filter(PaymentOrder.registration_id == reg.registration_id)
                .order_by(PaymentOrder.id.desc())
                .all()
            )
            if reg.payment_status in ("Paid", "Refund Initiated", "Partially Refunded", "Refunded"):
                gross_collected += int(reg.fee)
            elif reg.payment_status in ("Payment Pending", "Payment Failed", "Started"):
                outstanding += int(reg.fee)

            item = _serialize_registration(reg, user.role, payment_orders=orders)
            item["waiver"] = waiver_map.get(reg.waiver_id)
            item["refunds"] = refund_by_reg.get(reg.registration_id, [])
            rows.append(item)

        refunded_total = sum(int(rf.amount) for rf in refunds if rf.status == "Processed")
        finance_summary = {
            "as_of": datetime.now(timezone.utc).strftime("%d %b %Y, %H:%M UTC"),
            "gross_collected": gross_collected,
            "outstanding": outstanding,
            "refunded_total": refunded_total,
            "net_revenue": gross_collected - refunded_total,
        }
    finally:
        session.close()

    return render_template(
        "admin_finance.html",
        staff_user=user,
        registrations=rows,
        refunds=refunds,
        summary=finance_summary,
        error=request.args.get("error"),
        message=request.args.get("message"),
        active_nav="finance",
    )


@admin_bp.route("/admin/finance/waiver/<registration_id>", methods=["POST"])
@require_permission("record_waiver")
def record_waiver(registration_id):
    user = g.staff_user
    waiver_type = (request.form.get("waiver_type") or "Scholarship").strip()
    reason = (request.form.get("reason") or "").strip()
    reference_code = (request.form.get("reference_code") or "").strip()

    if waiver_type not in ("Waiver", "Scholarship"):
        return redirect(url_for("admin.finance_dashboard", error="Invalid waiver type."))
    if len(reason) < 5:
        return redirect(url_for("admin.finance_dashboard", error="A waiver reason (min 5 chars) is required."))

    session = get_session()
    try:
        reg = session.query(Registration).filter(Registration.registration_id == registration_id).first()
        if not reg:
            abort(404)

        waiver = Waiver(
            registration_id=reg.registration_id,
            waiver_type=waiver_type,
            amount=reg.fee,
            reason=reason,
            reference_code=reference_code or None,
            approved_by_id=user.id,
            approved_by_email=user.email,
        )
        session.add(waiver)
        session.flush()
        reg.waiver_id = waiver.id

        record_audit(
            session,
            actor_id=user.id,
            actor_email=user.email,
            actor_role=user.role,
            action="waiver_recorded",
            record_type="registration",
            record_id=reg.registration_id,
            new_value={"waiver_id": waiver.id, "waiver_type": waiver_type, "amount": reg.fee},
            reason=reason,
        )
        session.commit()
    finally:
        session.close()

    return redirect(url_for("admin.finance_dashboard", message=f"Recorded {waiver_type} for {registration_id}."))


@admin_bp.route("/admin/finance/reconcile/<int:order_id>", methods=["POST"])
@require_permission("view_finance")
def reconcile_order(order_id):
    user = g.staff_user
    session = get_session()
    try:
        order = session.get(PaymentOrder, order_id)
        if not order:
            abort(404)
        old_val = order.reconciled
        order.reconciled = not old_val
        order.settlement_status = "Settled" if order.reconciled else "Pending"
        record_audit(
            session,
            actor_id=user.id,
            actor_email=user.email,
            actor_role=user.role,
            action="payment_reconciled",
            record_type="payment_order",
            record_id=order.gateway_order_id,
            old_value={"reconciled": old_val},
            new_value={"reconciled": order.reconciled, "settlement_status": order.settlement_status},
        )
        session.commit()
    finally:
        session.close()

    return redirect(url_for("admin.finance_dashboard", message="Updated reconciliation status."))


@admin_bp.route("/admin/finance/refund/<registration_id>", methods=["POST"])
@require_permission("manage_refunds")
def create_refund_request(registration_id):
    user = g.staff_user
    refund_type = (request.form.get("refund_type") or "Full").strip()
    reason = (request.form.get("reason") or "").strip()
    raw_amount = (request.form.get("amount") or "").strip()

    if refund_type not in ("Full", "Partial") or len(reason) < 5:
        return redirect(url_for("admin.finance_dashboard", error="Valid refund type and reason (min 5 chars) required."))

    session = get_session()
    try:
        reg = session.query(Registration).filter(Registration.registration_id == registration_id).first()
        if not reg:
            abort(404)

        ok, err = validate_payment_transition(reg.payment_status, "Refund Initiated")
        if not ok:
            return redirect(url_for("admin.finance_dashboard", error=err))

        amount = reg.fee if refund_type == "Full" else int(raw_amount or 0)
        if amount <= 0 or amount > reg.fee:
            return redirect(url_for("admin.finance_dashboard", error="Invalid refund amount."))

        order = (
            session.query(PaymentOrder)
            .filter(PaymentOrder.registration_id == registration_id)
            .order_by(PaymentOrder.id.desc())
            .first()
        )

        old_status = reg.payment_status
        reg.payment_status = "Refund Initiated"
        rf = RefundRequest(
            registration_id=registration_id,
            payment_order_id=order.id if order else None,
            amount=amount,
            refund_type=refund_type,
            reason=reason,
            status="Requested",
            requested_by_email=user.email,
        )
        session.add(rf)
        session.flush()
        record_audit(
            session,
            actor_id=user.id,
            actor_email=user.email,
            actor_role=user.role,
            action="refund_requested",
            record_type="refund_request",
            record_id=registration_id,
            old_value={"payment_status": old_status},
            new_value={"payment_status": "Refund Initiated", "amount": amount, "refund_type": refund_type},
            reason=reason,
        )
        session.commit()
    finally:
        session.close()

    return redirect(url_for("admin.finance_dashboard", message=f"Refund initiated for {registration_id}."))


@admin_bp.route("/admin/finance/refund/<int:refund_id>/decision", methods=["POST"])
@require_permission("manage_refunds")
def decide_refund(refund_id):
    user = g.staff_user
    decision = (request.form.get("decision") or "").strip()
    reason = (request.form.get("reason") or "Processed by Finance").strip()

    session = get_session()
    try:
        rf = session.get(RefundRequest, refund_id)
        if not rf or rf.status != "Requested":
            return redirect(url_for("admin.finance_dashboard", error="Refund request not pending."))

        reg = session.query(Registration).filter(Registration.registration_id == rf.registration_id).first()
        old_pay_status = reg.payment_status if reg else None

        if decision == "approve":
            rf.status = "Processed"
            rf.approved_by_email = user.email
            rf.gateway_refund_id = f"rfnd_sim_{rf.id:05d}"
            target_pay_status = "Refunded" if rf.refund_type == "Full" or rf.amount >= reg.fee else "Partially Refunded"
            if reg:
                reg.payment_status = target_pay_status
            if rf.payment_order_id:
                po = session.get(PaymentOrder, rf.payment_order_id)
                if po:
                    po.settlement_status = "Refunded"
            record_audit(
                session,
                actor_id=user.id,
                actor_email=user.email,
                actor_role=user.role,
                action="refund",
                record_type="registration",
                record_id=rf.registration_id,
                old_value={"payment_status": old_pay_status},
                new_value={"payment_status": target_pay_status, "amount": rf.amount, "gateway_refund_id": rf.gateway_refund_id},
                reason=reason,
            )
        elif decision == "reject":
            rf.status = "Rejected"
            rf.approved_by_email = user.email
            if reg and reg.payment_status == "Refund Initiated":
                reg.payment_status = "Paid"
            record_audit(
                session,
                actor_id=user.id,
                actor_email=user.email,
                actor_role=user.role,
                action="refund_rejected",
                record_type="registration",
                record_id=rf.registration_id,
                old_value={"payment_status": old_pay_status},
                new_value={"payment_status": "Paid", "refund_status": "Rejected"},
                reason=reason,
            )
        session.commit()
    finally:
        session.close()

    return redirect(url_for("admin.finance_dashboard", message=f"Refund #{refund_id} updated ({decision})."))


# ---------------------------------------------------------------------------
# 5. Batches / Cohorts Management & Roster Export
# ---------------------------------------------------------------------------

@admin_bp.route("/admin/batches", methods=["GET", "POST"])
@require_permission("manage_batches")
def manage_batches():
    user = g.staff_user
    session = get_session()
    error = request.args.get("error")
    message = request.args.get("message")

    try:
        if request.method == "POST":
            code = (request.form.get("code") or "").strip().upper()
            name = (request.form.get("name") or "").strip()
            programme = (request.form.get("programme") or "").strip()
            category = (request.form.get("category") or "all").strip()
            mode = (request.form.get("mode") or "").strip()
            start_date = (request.form.get("start_date") or "").strip()
            end_date = (request.form.get("end_date") or "").strip()
            capacity = int(request.form.get("capacity") or 30)
            auto_promote = request.form.get("auto_promote_waitlist") == "on"

            if not code or not name or not start_date or not end_date or capacity < 1:
                error = "Provide valid batch code, name, dates, and capacity."
            elif session.query(Batch).filter(Batch.code == code).first():
                error = f"Batch code '{code}' already exists."
            else:
                batch = Batch(
                    code=code,
                    name=name,
                    programme=programme,
                    category=category,
                    mode=mode,
                    start_date=start_date,
                    end_date=end_date,
                    capacity=capacity,
                    auto_promote_waitlist=auto_promote,
                )
                session.add(batch)
                session.flush()
                record_audit(
                    session,
                    actor_id=user.id,
                    actor_email=user.email,
                    actor_role=user.role,
                    action="batch_created",
                    record_type="batch",
                    record_id=code,
                    new_value={"name": name, "capacity": capacity, "auto_promote_waitlist": auto_promote},
                )
                session.commit()
                message = f"Batch '{code}' created."

        batches = session.query(Batch).order_by(Batch.id.desc()).all()
        batch_cards = []
        for b in batches:
            confirmed_cnt, waitlisted_cnt = get_batch_occupancy(session, b.id)
            members = session.query(Registration).filter(Registration.batch_id == b.id).all()
            batch_cards.append(
                {
                    "batch": b,
                    "confirmed_count": confirmed_cnt,
                    "waitlisted_count": waitlisted_cnt,
                    "members": members,
                }
            )
    finally:
        session.close()

    return render_template(
        "admin_batches.html",
        staff_user=user,
        batch_cards=batch_cards,
        batch_modes=BATCH_MODES,
        categories=CATEGORIES,
        error=error,
        message=message,
        active_nav="batches",
    )


@admin_bp.route("/admin/batches/<int:batch_id>/promote", methods=["POST"])
@require_permission("manage_batches")
def promote_batch_waitlist(batch_id):
    user = g.staff_user
    target_id = (request.form.get("registration_id") or "").strip() or None
    session = get_session()
    try:
        ok, info = promote_waitlist_for_batch(
            session,
            batch_id,
            actor_id=user.id,
            actor_email=user.email,
            actor_role=user.role,
            target_registration_id=target_id,
            force_manual=True,
        )
        session.commit()
    finally:
        session.close()

    if ok:
        return redirect(url_for("admin.manage_batches", message=f"Promoted {info} from waitlist to Confirmed."))
    return redirect(url_for("admin.manage_batches", error=info))


@admin_bp.route("/admin/batches/<int:batch_id>/roster")
@require_permission("export_data")
def export_batch_roster(batch_id):
    return redirect(url_for("admin.export_data", scope="registrations", batch_id=batch_id, format=request.args.get("format", "csv")))


# ---------------------------------------------------------------------------
# 6. Programme & Fee Configuration (Versioned)
# ---------------------------------------------------------------------------

@admin_bp.route("/admin/programmes", methods=["GET", "POST"])
@require_permission("manage_programmes")
def manage_programmes():
    user = g.staff_user
    session = get_session()
    error = request.args.get("error")
    message = request.args.get("message")

    try:
        if request.method == "POST":
            action = request.form.get("action")
            if action == "update_fee":
                prog_id = int(request.form.get("programme_id") or 0)
                new_fee = int(request.form.get("fee") or 0)
                gst_rate = float(request.form.get("gst_rate") or 18)
                gst_treatment = (request.form.get("gst_treatment") or "inclusive").strip()
                effective_from = (request.form.get("effective_from") or datetime.now(timezone.utc).strftime("%Y-%m-%d")).strip()

                old_prog = session.get(Programme, prog_id)
                if not old_prog or new_fee < 0:
                    error = "Invalid programme or fee."
                else:
                    old_prog.is_active = False
                    new_prog = Programme(
                        programme=old_prog.programme,
                        category=old_prog.category,
                        class_group=old_prog.class_group,
                        fee=new_fee,
                        duration=old_prog.duration,
                        gst_rate=gst_rate,
                        gst_treatment=gst_treatment,
                        effective_from=effective_from,
                        version=(old_prog.version or 1) + 1,
                        updated_by_email=user.email,
                        is_active=True,
                    )
                    session.add(new_prog)
                    record_audit(
                        session,
                        actor_id=user.id,
                        actor_email=user.email,
                        actor_role=user.role,
                        action="programme_fee_updated",
                        record_type="programme",
                        record_id=f"{old_prog.category}:{old_prog.class_group}",
                        old_value={"fee": old_prog.fee, "version": old_prog.version},
                        new_value={"fee": new_fee, "version": new_prog.version, "effective_from": effective_from},
                    )
                    session.commit()
                    message = f"Created fee v{new_prog.version} for {old_prog.category} ({old_prog.class_group}): ₹{new_fee:,}."

            elif action == "create_coupon":
                code = (request.form.get("code") or "").strip().upper()
                discount_type = (request.form.get("discount_type") or "flat").strip()
                discount_value = int(request.form.get("discount_value") or 0)
                applicable_category = (request.form.get("applicable_category") or "all").strip()
                if not code or discount_value <= 0 or discount_type not in ("flat", "percent"):
                    error = "Provide a valid coupon code and positive discount value."
                elif session.query(Coupon).filter(Coupon.code == code).first():
                    error = f"Coupon '{code}' already exists."
                else:
                    session.add(
                        Coupon(
                            code=code,
                            discount_type=discount_type,
                            discount_value=discount_value,
                            applicable_category=applicable_category,
                            is_active=True,
                        )
                    )
                    record_audit(
                        session,
                        actor_id=user.id,
                        actor_email=user.email,
                        actor_role=user.role,
                        action="coupon_created",
                        record_type="coupon",
                        record_id=code,
                        new_value={"type": discount_type, "value": discount_value},
                    )
                    session.commit()
                    message = f"Coupon '{code}' created."

            elif action == "update_refund_policy":
                policy_text = (request.form.get("refund_policy_text") or "").strip()
                if len(policy_text) < 10:
                    error = "Refund policy text is too short."
                else:
                    setting = session.get(PolicySetting, "refund_policy_text")
                    old_val = setting.value if setting else ""
                    new_ver = (setting.version + 1) if setting else 1
                    if setting:
                        setting.value = policy_text
                        setting.version = new_ver
                        setting.updated_by_email = user.email
                    else:
                        session.add(
                            PolicySetting(
                                key="refund_policy_text",
                                value=policy_text,
                                version=new_ver,
                                updated_by_email=user.email,
                            )
                        )
                    record_audit(
                        session,
                        actor_id=user.id,
                        actor_email=user.email,
                        actor_role=user.role,
                        action="refund_policy_updated",
                        record_type="policy_setting",
                        record_id="refund_policy_text",
                        old_value={"version": new_ver - 1, "text": old_val[:120]},
                        new_value={"version": new_ver, "text": policy_text[:120]},
                    )
                    session.commit()
                    message = f"Refund policy updated to v{new_ver}."

        active_programmes = (
            session.query(Programme)
            .filter(Programme.is_active.is_(True))
            .order_by(Programme.id.asc())
            .all()
        )
        programme_history = (
            session.query(Programme)
            .filter(Programme.is_active.is_(False))
            .order_by(Programme.id.desc())
            .limit(20)
            .all()
        )
        coupons = session.query(Coupon).order_by(Coupon.id.desc()).all()
        refund_policy = session.get(PolicySetting, "refund_policy_text")
    finally:
        session.close()

    return render_template(
        "admin_programmes.html",
        staff_user=user,
        active_programmes=active_programmes,
        programme_history=programme_history,
        coupons=coupons,
        refund_policy=refund_policy,
        categories=CATEGORIES,
        error=error,
        message=message,
        active_nav="programmes",
    )


# ---------------------------------------------------------------------------
# 7. Communications (Email Templates & Sent Log)
# ---------------------------------------------------------------------------

@admin_bp.route("/admin/communications", methods=["GET", "POST"])
@require_permission("manage_communications")
def communications():
    user = g.staff_user
    session = get_session()
    message = None

    try:
        if request.method == "POST":
            tmpl_id = int(request.form.get("template_id") or 0)
            subject = (request.form.get("subject_template") or "").strip()
            intro = (request.form.get("body_intro") or "").strip()
            tmpl = session.get(EmailTemplate, tmpl_id)
            if tmpl and subject and intro:
                tmpl.subject_template = subject
                tmpl.body_intro = intro
                tmpl.updated_by_email = user.email
                record_audit(
                    session,
                    actor_id=user.id,
                    actor_email=user.email,
                    actor_role=user.role,
                    action="email_template_updated",
                    record_type="email_template",
                    record_id=tmpl.template_key,
                    new_value={"subject_template": subject},
                )
                session.commit()
                message = f"Updated template '{tmpl.template_key}'."

        templates = session.query(EmailTemplate).order_by(EmailTemplate.id.asc()).all()
        email_logs = session.query(EmailLog).order_by(EmailLog.id.desc()).limit(100).all()
    finally:
        session.close()

    return render_template(
        "admin_communications.html",
        staff_user=user,
        templates=templates,
        email_logs=email_logs,
        message=message,
        active_nav="communications",
    )


# ---------------------------------------------------------------------------
# 8. Exports (CSV / XLSX with Default Sensitive-Field Masking & Audit Trail)
# ---------------------------------------------------------------------------

@admin_bp.route("/admin/export")
@require_permission("export_data")
def export_data():
    user = g.staff_user
    scope = (request.args.get("scope") or "registrations").strip()
    fmt = (request.args.get("format") or "csv").strip().lower()
    include_sensitive = request.args.get("include_sensitive") == "1"
    ids_raw = (request.args.get("ids") or "").strip()

    if fmt not in ("csv", "xlsx") or scope not in ("registrations", "finance"):
        abort(400)

    session = get_session()
    try:
        if ids_raw:
            id_list = [i.strip() for i in ids_raw.split(",") if i.strip()]
            rows = (
                session.query(Registration)
                .filter(Registration.registration_id.in_(id_list))
                .order_by(Registration.id.desc())
                .all()
            )
        else:
            rows, _ = _query_filtered_registrations(session, request.args)

        batches = session.query(Batch).all()
        batch_map = {b.id: b for b in batches}
        serialized = [_serialize_registration(r, user.role, batch_map=batch_map) for r in rows]

        headers, data_rows = build_export_rows(
            serialized,
            role=user.role,
            scope=scope,
            include_sensitive=include_sensitive,
        )

        record_audit(
            session,
            actor_id=user.id,
            actor_email=user.email,
            actor_role=user.role,
            action="export",
            record_type=scope,
            record_id=f"{scope}.{fmt}",
            new_value={
                "format": fmt,
                "row_count": len(data_rows),
                "include_sensitive": include_sensitive and user.role in (ROLE_SUPER_ADMIN, "Academy Admin"),
            },
        )
        session.commit()
    finally:
        session.close()

    if fmt == "xlsx":
        content = render_xlsx_bytes(headers, data_rows, sheet_title=scope.title())
        return Response(
            content,
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename=hnnoix_{scope}.xlsx"},
        )

    content = render_csv_bytes(headers, data_rows)
    return Response(
        content,
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename=hnnoix_{scope}.csv"},
    )


# ---------------------------------------------------------------------------
# 9. Audit Logs & Staff Roles (Super Admin Only)
# ---------------------------------------------------------------------------

@admin_bp.route("/admin/audit-logs")
@require_permission("view_audit_logs")
def audit_logs():
    action_filter = (request.args.get("action") or "").strip()
    actor_filter = (request.args.get("actor") or "").strip().lower()
    record_filter = (request.args.get("record_id") or "").strip()
    date_from = (request.args.get("date_from") or "").strip()
    date_to = (request.args.get("date_to") or "").strip()

    session = get_session()
    try:
        query = session.query(AuditLog)
        if action_filter:
            query = query.filter(AuditLog.action == action_filter)
        if actor_filter:
            query = query.filter(func.lower(AuditLog.actor_email).like(f"%{actor_filter}%"))
        if record_filter:
            query = query.filter(AuditLog.record_id == record_filter)
        if date_from:
            query = query.filter(AuditLog.created_at >= datetime.strptime(date_from, "%Y-%m-%d").replace(tzinfo=timezone.utc))
        if date_to:
            query = query.filter(
                AuditLog.created_at <= datetime.strptime(date_to, "%Y-%m-%d").replace(hour=23, minute=59, second=59, tzinfo=timezone.utc)
            )
        logs = query.order_by(AuditLog.id.desc()).limit(250).all()
    finally:
        session.close()

    return render_template(
        "admin_audit_logs.html",
        staff_user=g.staff_user,
        logs=logs,
        filters={
            "action": action_filter,
            "actor": actor_filter,
            "record_id": record_filter,
            "date_from": date_from,
            "date_to": date_to,
        },
        active_nav="audit",
    )


@admin_bp.route("/admin/staff", methods=["GET", "POST"])
@require_permission("manage_staff_roles")
def manage_staff():
    user = g.staff_user
    session = get_session()
    error = None
    message = None

    try:
        if request.method == "POST":
            action = request.form.get("action")
            if action == "create":
                email = (request.form.get("email") or "").strip().lower()
                full_name = (request.form.get("full_name") or "").strip()
                role = (request.form.get("role") or "").strip()
                password = request.form.get("password") or ""

                if not email or not full_name or role not in ALL_ROLES or len(password) < 8:
                    error = "Provide valid email, full name, role, and password (min 8 chars)."
                elif session.query(StaffUser).filter(StaffUser.email == email).first():
                    error = "A staff user with that email already exists."
                else:
                    new_staff = StaffUser(
                        email=email,
                        full_name=full_name,
                        role=role,
                        password_hash=generate_password_hash(password),
                        mfa_enabled=False,
                        is_active=True,
                    )
                    session.add(new_staff)
                    session.flush()
                    record_audit(
                        session,
                        actor_id=user.id,
                        actor_email=user.email,
                        actor_role=user.role,
                        action="staff_created",
                        record_type="staff_user",
                        record_id=new_staff.id,
                        new_value={"email": email, "role": role},
                    )
                    session.commit()
                    message = f"Created staff account for {email} ({role})."

            elif action == "update_role":
                target_id = int(request.form.get("staff_id") or 0)
                new_role = (request.form.get("role") or "").strip()
                target = session.get(StaffUser, target_id)
                if not target or new_role not in ALL_ROLES:
                    error = "Invalid staff user or role."
                else:
                    old_role = target.role
                    target.role = new_role
                    record_audit(
                        session,
                        actor_id=user.id,
                        actor_email=user.email,
                        actor_role=user.role,
                        action="role_change",
                        record_type="staff_user",
                        record_id=target.id,
                        old_value={"role": old_role},
                        new_value={"role": new_role},
                    )
                    session.commit()
                    message = f"Updated role for {target.email} to {new_role}."

        staff_users = session.query(StaffUser).order_by(StaffUser.id.asc()).all()
    finally:
        session.close()

    return render_template(
        "admin_staff.html",
        staff_user=user,
        staff_users=staff_users,
        all_roles=ALL_ROLES,
        error=error,
        message=message,
        active_nav="staff",
    )


# ---------------------------------------------------------------------------
# Protected Admin JSON APIs
# ---------------------------------------------------------------------------

@admin_bp.route("/admin/api/overview")
@require_permission("view_overview")
def api_overview():
    session = get_session()
    try:
        return jsonify(compute_overview_analytics(session, categories=CATEGORIES)), 200
    finally:
        session.close()


@admin_bp.route("/admin/api/registrations")
@require_permission("view_registrations")
def api_registrations():
    user = g.staff_user
    session = get_session()
    try:
        rows = session.query(Registration).order_by(Registration.id.desc()).all()
        return jsonify([_serialize_registration(r, user.role) for r in rows]), 200
    finally:
        session.close()


@admin_bp.route("/admin/api/registrations/<registration_id>")
@require_permission("view_registration_detail")
def api_registration_detail(registration_id):
    user = g.staff_user
    session = get_session()
    try:
        reg = (
            session.query(Registration)
            .filter(Registration.registration_id == registration_id)
            .first()
        )
        if not reg:
            return jsonify({"error": "Registration not found."}), 404

        if reg.category == "junior":
            record_audit(
                session,
                actor_id=user.id,
                actor_email=user.email,
                actor_role=user.role,
                action="minor_record_view",
                record_type="registration",
                record_id=reg.registration_id,
            )
            session.commit()

        orders = (
            session.query(PaymentOrder)
            .filter(PaymentOrder.registration_id == registration_id)
            .all()
        )
        return jsonify(_serialize_registration(reg, user.role, payment_orders=orders)), 200
    finally:
        session.close()


@admin_bp.route("/admin/api/registrations/<registration_id>/status", methods=["POST"])
@require_permission("update_enrolment_status")
def api_update_status(registration_id):
    user = g.staff_user
    data = request.get_json(silent=True) or {}
    new_status = (data.get("enrolment_status") or "").strip()
    reason = (data.get("reason") or "").strip()
    if not reason:
        return jsonify({"error": "Reason is required for status changes."}), 400

    session = get_session()
    try:
        reg = (
            session.query(Registration)
            .filter(Registration.registration_id == registration_id)
            .first()
        )
        if not reg:
            return jsonify({"error": "Registration not found."}), 404

        old_status = reg.enrolment_status
        ok, err = validate_enrolment_transition(
            old_status,
            new_status,
            payment_status=reg.payment_status,
            has_waiver=(reg.waiver_id is not None),
        )
        if not ok:
            return jsonify({"error": err}), 400

        reg.enrolment_status = new_status
        reg.updated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        record_audit(
            session,
            actor_id=user.id,
            actor_email=user.email,
            actor_role=user.role,
            action="status_change",
            record_type="registration",
            record_id=reg.registration_id,
            old_value={"enrolment_status": old_status},
            new_value={"enrolment_status": new_status},
            reason=reason,
        )
        session.commit()
        return jsonify({"registration_id": reg.registration_id, "enrolment_status": new_status}), 200
    finally:
        session.close()


@admin_bp.route("/admin/api/finance")
@require_permission("view_finance")
def api_finance():
    user = g.staff_user
    session = get_session()
    try:
        regs = session.query(Registration).order_by(Registration.id.desc()).all()
        result = []
        for reg in regs:
            orders = (
                session.query(PaymentOrder)
                .filter(PaymentOrder.registration_id == reg.registration_id)
                .all()
            )
            result.append(_serialize_registration(reg, user.role, payment_orders=orders))
        return jsonify(result), 200
    finally:
        session.close()


@admin_bp.route("/admin/api/audit-logs")
@require_permission("view_audit_logs")
def api_audit_logs():
    session = get_session()
    try:
        logs = session.query(AuditLog).order_by(AuditLog.id.desc()).limit(250).all()
        return (
            jsonify(
                [
                    {
                        "id": log.id,
                        "actor_email": log.actor_email,
                        "actor_role": log.actor_role,
                        "action": log.action,
                        "record_type": log.record_type,
                        "record_id": log.record_id,
                        "old_value": log.old_value,
                        "new_value": log.new_value,
                        "reason": log.reason,
                        "created_at": str(log.created_at),
                    }
                    for log in logs
                ]
            ),
            200,
        )
    finally:
        session.close()


# ---------------------------------------------------------------------------
# Phase 4: Contact Us Messages Triage Inbox
# ---------------------------------------------------------------------------

CONTACT_STATUSES = ("New", "In progress", "Closed")


@admin_bp.route("/admin/messages")
@require_permission("view_contact_messages")
def messages_inbox():
    status_filter = (request.args.get("status") or "").strip()
    interest_filter = (request.args.get("interest") or "").strip()
    q = (request.args.get("q") or "").strip()

    db = get_session()
    try:
        query = db.query(ContactMessage)
        if status_filter in CONTACT_STATUSES:
            query = query.filter(ContactMessage.status == status_filter)
        if interest_filter:
            query = query.filter(ContactMessage.interest == interest_filter)
        if q:
            like = f"%{q}%"
            query = query.filter(
                (ContactMessage.reference_code.ilike(like))
                | (ContactMessage.full_name.ilike(like))
                | (ContactMessage.email.ilike(like))
                | (ContactMessage.organisation.ilike(like))
            )

        messages_list = query.order_by(ContactMessage.created_at.desc(), ContactMessage.id.desc()).limit(250).all()

        counts = {s: db.query(ContactMessage).filter(ContactMessage.status == s).count() for s in CONTACT_STATUSES}
        distinct_interests = [
            row[0]
            for row in db.query(ContactMessage.interest).distinct().order_by(ContactMessage.interest).all()
            if row[0]
        ]

        return render_template(
            "admin_messages.html",
            messages_list=messages_list,
            counts=counts,
            statuses=CONTACT_STATUSES,
            interests=distinct_interests,
            status_filter=status_filter,
            interest_filter=interest_filter,
            q=q,
            staff_user=g.staff_user,
            active_nav="messages",
        )
    finally:
        db.close()


@admin_bp.route("/admin/messages/<int:msg_id>/status", methods=["POST"])
@require_permission("manage_contact_messages")
def update_contact_message_status(msg_id: int):
    new_status = (request.form.get("status") or "").strip()
    admin_notes = (request.form.get("admin_notes") or "").strip()[:1000]
    if new_status not in CONTACT_STATUSES:
        abort(400, "Invalid message status.")

    db = get_session()
    try:
        msg = db.get(ContactMessage, msg_id)
        if not msg:
            abort(404)

        old_status = msg.status
        msg.status = new_status
        if admin_notes or request.form.get("admin_notes") is not None:
            msg.admin_notes = admin_notes or None

        record_audit(
            db,
            actor_id=g.staff_user.id,
            actor_email=g.staff_user.email,
            actor_role=g.staff_user.role,
            action="contact_message_status_updated",
            record_type="ContactMessage",
            record_id=msg.reference_code,
            old_value=old_status,
            new_value=new_status,
            reason=admin_notes or None,
        )
        db.commit()
    finally:
        db.close()

    return redirect(url_for("admin.messages_inbox"))


@admin_bp.route("/admin/api/messages", methods=["GET"])
@require_permission("view_contact_messages")
def api_list_contact_messages():
    status_filter = (request.args.get("status") or "").strip()
    db = get_session()
    try:
        query = db.query(ContactMessage)
        if status_filter in CONTACT_STATUSES:
            query = query.filter(ContactMessage.status == status_filter)
        rows = query.order_by(ContactMessage.created_at.desc()).limit(250).all()
        return (
            jsonify(
                [
                    {
                        "id": m.id,
                        "reference_code": m.reference_code,
                        "full_name": m.full_name,
                        "email": m.email,
                        "phone": m.phone,
                        "organisation": m.organisation,
                        "interest": m.interest,
                        "routed_to": m.routed_to,
                        "status": m.status,
                        "email_delivery_status": m.email_delivery_status,
                        "created_at": str(m.created_at),
                    }
                    for m in rows
                ]
            ),
            200,
        )
    finally:
        db.close()
