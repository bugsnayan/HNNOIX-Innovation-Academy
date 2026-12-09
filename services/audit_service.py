"""
Immutable audit logging service.
Records actor, role, action, target record, old/new values, reason, IP, and timestamp.
"""

import json
from flask import request
from models import AuditLog


def _serialize(val):
    if val is None:
        return None
    if isinstance(val, str):
        return val
    return json.dumps(val, default=str)


def get_client_ip():
    """Extract client IP safely (supports X-Forwarded-For on Vercel)."""
    try:
        forwarded = request.headers.get("X-Forwarded-For", "")
        if forwarded:
            return forwarded.split(",")[0].strip()[:64]
        return (request.remote_addr or "")[:64]
    except RuntimeError:
        return None


def record_audit(
    session,
    *,
    actor_id=None,
    actor_email="system",
    actor_role="System",
    action,
    record_type,
    record_id=None,
    old_value=None,
    new_value=None,
    reason=None,
    ip_address=None,
):
    """Append an immutable audit log entry within the provided DB session."""
    entry = AuditLog(
        actor_id=actor_id,
        actor_email=actor_email,
        actor_role=actor_role,
        action=action,
        record_type=record_type,
        record_id=str(record_id) if record_id is not None else None,
        old_value=_serialize(old_value),
        new_value=_serialize(new_value),
        reason=reason,
        ip_address=ip_address if ip_address is not None else get_client_ip(),
    )
    session.add(entry)
    return entry
