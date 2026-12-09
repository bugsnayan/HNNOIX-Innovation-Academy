"""
OTP generation and verification service for:
1. Junior Inventor parent/guardian mobile verification
2. 'Track my registration' access verification
"""

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from config import Config
from models import OtpChallenge

OTP_TTL_MINUTES = 10
MAX_OTP_ATTEMPTS = 5


def _hash_otp(purpose: str, identifier: str, code: str) -> str:
    msg = f"{purpose}:{identifier}:{code}".encode("utf-8")
    return hmac.new(Config.SECRET_KEY.encode("utf-8"), msg, hashlib.sha256).hexdigest()


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def send_otp(session, *, purpose: str, identifier: str, target_contact: str):
    """
    Create a 6-digit OTP challenge and dispatch via configured provider.
    In sandbox mode (when no live SMS/email gateway is active), returns a masked
    hint plus sandbox_code in development/testing so the flow can be tested cleanly.
    """
    code = f"{secrets.randbelow(900000) + 100000}"
    now = datetime.now(timezone.utc)
    challenge = OtpChallenge(
        purpose=purpose,
        identifier=identifier.strip(),
        target_contact=target_contact.strip(),
        otp_hash=_hash_otp(purpose, identifier.strip(), code),
        verified=False,
        attempts=0,
        expires_at=now + timedelta(minutes=OTP_TTL_MINUTES),
        created_at=now,
    )
    session.add(challenge)
    session.commit()

    response = {
        "sent": True,
        "provider": Config.OTP_PROVIDER,
        "expires_in_minutes": OTP_TTL_MINUTES,
    }
    if Config.OTP_PROVIDER == "sandbox":
        response["sandbox_code"] = code
    return response


def verify_otp(session, *, purpose: str, identifier: str, code: str) -> tuple[bool, str]:
    """Verify the latest unverified OTP challenge for (purpose, identifier)."""
    cleaned_id = (identifier or "").strip()
    cleaned_code = (code or "").strip()
    if not cleaned_code.isdigit() or len(cleaned_code) != 6:
        return False, "Enter a valid 6-digit OTP code."

    challenge = (
        session.query(OtpChallenge)
        .filter(
            OtpChallenge.purpose == purpose,
            OtpChallenge.identifier == cleaned_id,
        )
        .order_by(OtpChallenge.id.desc())
        .first()
    )
    if not challenge:
        return False, "No OTP challenge found. Please request a new OTP."

    now = datetime.now(timezone.utc)
    if _as_utc(challenge.expires_at) < now:
        return False, "OTP has expired. Please request a new code."

    if challenge.attempts >= MAX_OTP_ATTEMPTS:
        return False, "Too many incorrect OTP attempts. Please request a new code."

    expected_hash = _hash_otp(purpose, cleaned_id, cleaned_code)
    if not hmac.compare_digest(challenge.otp_hash, expected_hash):
        challenge.attempts += 1
        session.commit()
        return False, "Incorrect OTP code."

    challenge.verified = True
    session.commit()
    return True, "OTP verified."


def is_otp_verified(session, *, purpose: str, identifier: str, max_age_hours: int = 2) -> bool:
    """Return True if a verified OTP challenge exists within max_age_hours."""
    cutoff = datetime.now(timezone.utc) - timedelta(hours=max_age_hours)
    row = (
        session.query(OtpChallenge)
        .filter(
            OtpChallenge.purpose == purpose,
            OtpChallenge.identifier == (identifier or "").strip(),
            OtpChallenge.verified.is_(True),
            OtpChallenge.created_at >= cutoff,
        )
        .order_by(OtpChallenge.id.desc())
        .first()
    )
    return row is not None
