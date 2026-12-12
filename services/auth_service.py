"""
Staff authentication, TOTP MFA, deny-by-default RBAC permissions,
and role-based data redaction helpers.
"""

from functools import wraps
import pyotp
from flask import abort, g, jsonify, render_template, request, session as flask_session

from db import get_session
from models import StaffUser

ROLE_SUPER_ADMIN = "Super Admin"
ROLE_ACADEMY_ADMIN = "Academy Admin"
ROLE_COORDINATOR = "Admissions Coordinator"
ROLE_FINANCE = "Finance User"
ROLE_VIEWER = "Management Viewer"

ALL_ROLES = [
    ROLE_SUPER_ADMIN,
    ROLE_ACADEMY_ADMIN,
    ROLE_COORDINATOR,
    ROLE_FINANCE,
    ROLE_VIEWER,
]

# Privileged roles that require TOTP MFA before accessing /admin
PRIVILEGED_MFA_ROLES = {
    ROLE_SUPER_ADMIN,
    ROLE_ACADEMY_ADMIN,
    ROLE_FINANCE,
}

# Deny-by-default permission matrix
PERMISSIONS = {
    "view_overview": {ROLE_SUPER_ADMIN, ROLE_ACADEMY_ADMIN, ROLE_VIEWER},
    "view_registrations": {ROLE_SUPER_ADMIN, ROLE_ACADEMY_ADMIN, ROLE_COORDINATOR},
    "view_registration_detail": {ROLE_SUPER_ADMIN, ROLE_ACADEMY_ADMIN, ROLE_COORDINATOR},
    "update_enrolment_status": {ROLE_SUPER_ADMIN, ROLE_ACADEMY_ADMIN, ROLE_COORDINATOR},
    "view_finance": {ROLE_SUPER_ADMIN, ROLE_FINANCE},
    "record_waiver": {ROLE_SUPER_ADMIN, ROLE_FINANCE},
    "manage_refunds": {ROLE_SUPER_ADMIN, ROLE_FINANCE},
    "manage_batches": {ROLE_SUPER_ADMIN, ROLE_ACADEMY_ADMIN},
    "manage_programmes": {ROLE_SUPER_ADMIN, ROLE_ACADEMY_ADMIN},
    "manage_communications": {ROLE_SUPER_ADMIN, ROLE_ACADEMY_ADMIN},
    "view_contact_messages": {ROLE_SUPER_ADMIN, ROLE_ACADEMY_ADMIN, ROLE_COORDINATOR},
    "manage_contact_messages": {ROLE_SUPER_ADMIN, ROLE_ACADEMY_ADMIN, ROLE_COORDINATOR},
    "export_data": {ROLE_SUPER_ADMIN, ROLE_ACADEMY_ADMIN, ROLE_FINANCE},
    "view_audit_logs": {ROLE_SUPER_ADMIN},
    "manage_staff_roles": {ROLE_SUPER_ADMIN},
}


def has_permission(role: str, permission: str) -> bool:
    """Deny-by-default permission check."""
    allowed = PERMISSIONS.get(permission, set())
    return role in allowed


def get_current_staff_user():
    """Load the authenticated staff user from session, or return None."""
    user_id = flask_session.get("staff_user_id")
    if not user_id:
        return None
    db = get_session()
    try:
        user = db.get(StaffUser, user_id)
        if not user or not user.is_active:
            return None
        return user
    finally:
        db.close()


def verify_totp_code(secret: str, code: str) -> bool:
    """Verify a 6-digit TOTP code with a 1-step tolerance window."""
    if not secret or not code:
        return False
    cleaned = code.strip().replace(" ", "")
    if not cleaned.isdigit():
        return False
    totp = pyotp.TOTP(secret)
    return bool(totp.verify(cleaned, valid_window=1))


def generate_totp_secret() -> str:
    """Create a fresh base32 TOTP secret for MFA enrollment."""
    return pyotp.random_base32()


def build_totp_uri(email: str, secret: str) -> str:
    """Build otpauth:// provisioning URI for authenticator apps."""
    return pyotp.TOTP(secret).provisioning_uri(
        name=email, issuer_name="HNNOIX Innovation Academy"
    )


def _unauthorized_response():
    """Return 401 JSON for API endpoints or 401 HTML login prompt for pages."""
    if request.path.startswith("/admin/api/") or request.is_json:
        return jsonify({"error": "Authentication required."}), 401
    return render_template("admin_unauthorized.html"), 401


def _forbidden_response(message="You do not have permission to access this resource."):
    """Return 403 JSON for API endpoints or 403 HTML error page."""
    if request.path.startswith("/admin/api/") or request.is_json:
        return jsonify({"error": message}), 403
    return render_template("admin_forbidden.html", message=message), 403


def require_permission(permission: str):
    """
    Decorator enforcing authenticated staff session + explicit RBAC permission.
    Returns 401 when unauthenticated and 403 when role lacks permission.
    """

    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            user = get_current_staff_user()
            if user is None:
                return _unauthorized_response()

            # Enforce MFA completion for privileged roles
            if user.role in PRIVILEGED_MFA_ROLES and not flask_session.get("mfa_verified"):
                return _unauthorized_response()

            if not has_permission(user.role, permission):
                return _forbidden_response(
                    f"Role '{user.role}' is not permitted to perform '{permission}'."
                )

            g.staff_user = user
            return fn(*args, **kwargs)

        return wrapper

    return decorator


def sanitize_registration_for_role(reg_dict: dict, role: str) -> dict:
    """
    Apply role-based field redaction:
    - Finance User does NOT see full minor (junior) personal profiles.
    - Admissions Coordinator does NOT see payment gateway internals.
    """
    data = dict(reg_dict)

    if role == ROLE_COORDINATOR:
        data.pop("gateway_order_id", None)
        data.pop("gateway_payment_id", None)
        data.pop("payment_orders", None)

    if role == ROLE_FINANCE and data.get("category") == "junior":
        data["full_name"] = "[Minor – Masked for Finance]"
        data["dob"] = "[Redacted]"
        data["age"] = None
        data["email"] = "[Redacted]"
        data["mobile"] = "[Redacted]"
        data["parsed_form_data"] = {
            "note": "Minor personal profile details are restricted from Finance role.",
            "student_class": (data.get("parsed_form_data") or {}).get("student_class"),
        }

    return data
