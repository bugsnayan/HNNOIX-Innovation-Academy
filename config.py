"""
Centralized environment-driven configuration for HNNOIX Innovation Academy.
All secrets and provider credentials come from environment variables.
"""

import os


def _as_bool(value, default=False):
    if value is None:
        return default
    return str(value).strip().lower() in ("1", "true", "yes", "on")


class Config:
    """Application settings loaded from environment variables."""

    FLASK_ENV = os.environ.get("FLASK_ENV", "production")
    TESTING = _as_bool(os.environ.get("TESTING"), default=False)

    SECRET_KEY = os.environ.get("SECRET_KEY") or (
        "dev-only-insecure-secret-key-change-me"
        if FLASK_ENV == "development" or TESTING
        else os.urandom(32).hex()
    )

    # Cookie hardening
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = _as_bool(
        os.environ.get("SESSION_COOKIE_SECURE"),
        default=(FLASK_ENV != "development" and not TESTING),
    )
    WTF_CSRF_TIME_LIMIT = 3600

    # Database URI: prefers DATABASE_URL (PostgreSQL), falls back to local SQLite
    @staticmethod
    def get_database_url():
        env_url = (os.environ.get("DATABASE_URL") or "").strip()
        if env_url:
            if env_url.startswith("postgres://"):
                return "postgresql+psycopg://" + env_url[len("postgres://") :]
            if env_url.startswith("postgresql://"):
                return "postgresql+psycopg://" + env_url[len("postgresql://") :]
            return env_url

        if os.environ.get("HNNOIX_DB_PATH"):
            return f"sqlite:///{os.environ['HNNOIX_DB_PATH']}"

        if os.environ.get("VERCEL"):
            return "sqlite:////tmp/hnnoix.db"

        base_dir = os.path.dirname(os.path.abspath(__file__))
        return f"sqlite:///{os.path.join(base_dir, 'hnnoix.db')}"

    # Brand & Institutional Contact (configurable placeholders)
    ORG_NAME = os.environ.get("ORG_NAME", "HNNOIX Innovation Academy")
    SUPPORT_EMAIL = os.environ.get("SUPPORT_EMAIL", "admissions@hnnoix.org")
    SUPPORT_PHONE = os.environ.get("SUPPORT_PHONE", "+91-124-4000-1200")
    ORG_ADDRESS = os.environ.get(
        "ORG_ADDRESS",
        "Gurugram, Haryana, India",
    )
    BRAND_PRIMARY_HEX = os.environ.get("BRAND_PRIMARY_HEX", "#0B2545")
    BRAND_ACCENT_HEX = os.environ.get("BRAND_ACCENT_HEX", "#C26D1F")

    # Fee & Tax Configuration (configurable placeholders until confirmed)
    GST_RATE_PERCENT = float(os.environ.get("GST_RATE_PERCENT", "18"))
    # 'inclusive' keeps published fee as total payable; 'exclusive' adds GST on top
    GST_TREATMENT = os.environ.get("GST_TREATMENT", "inclusive").strip().lower()
    COLLEGE_ID_UPLOAD_REQUIRED = _as_bool(
        os.environ.get("COLLEGE_ID_UPLOAD_REQUIRED"), default=False
    )
    PARENT_OTP_REQUIRED = _as_bool(
        os.environ.get("PARENT_OTP_REQUIRED"), default=True
    )

    # Razorpay configuration (Test Mode)
    RAZORPAY_KEY_ID = (os.environ.get("RAZORPAY_KEY_ID") or "").strip()
    RAZORPAY_KEY_SECRET = (os.environ.get("RAZORPAY_KEY_SECRET") or "").strip()
    RAZORPAY_WEBHOOK_SECRET = (os.environ.get("RAZORPAY_WEBHOOK_SECRET") or "").strip()

    # CAPTCHA / Bot protection configuration
    CAPTCHA_ENABLED = _as_bool(os.environ.get("CAPTCHA_ENABLED"), default=False)
    CAPTCHA_PROVIDER = (os.environ.get("CAPTCHA_PROVIDER") or "turnstile").strip().lower()
    CAPTCHA_SITE_KEY = (os.environ.get("CAPTCHA_SITE_KEY") or "").strip()
    CAPTCHA_SECRET_KEY = (os.environ.get("CAPTCHA_SECRET_KEY") or "").strip()

    # OTP & Email providers ('sandbox' logs safely without external API calls)
    OTP_PROVIDER = (os.environ.get("OTP_PROVIDER") or "sandbox").strip().lower()
    EMAIL_PROVIDER = (os.environ.get("EMAIL_PROVIDER") or "sandbox").strip().lower()
    RESEND_API_KEY = (os.environ.get("RESEND_API_KEY") or "").strip()
    EMAIL_FROM = os.environ.get("EMAIL_FROM", "HNNOIX Admissions <admissions@hnnoix.org>")
    BASE_URL = (os.environ.get("BASE_URL") or "http://127.0.0.1:5000").rstrip("/")

    # Document Upload Storage
    UPLOAD_FOLDER = os.environ.get("UPLOAD_FOLDER") or (
        "/tmp/hnnoix_uploads"
        if os.environ.get("VERCEL")
        else os.path.join(os.path.dirname(os.path.abspath(__file__)), "uploads")
    )
    MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB

    # Payment reminder schedule (hours after creation) & Cron secret
    REMINDER_HOURS = [
        int(h.strip())
        for h in os.environ.get("REMINDER_HOURS", "1,24,72").split(",")
        if h.strip().isdigit()
    ]
    CRON_SECRET = (os.environ.get("CRON_SECRET") or "dev-cron-secret").strip()

    # Rate limit thresholds
    RATE_LIMIT_ENABLED = _as_bool(os.environ.get("RATE_LIMIT_ENABLED"), default=True)
    RATE_LIMIT_REGISTRATIONS_PER_HOUR = int(
        os.environ.get("RATE_LIMIT_REGISTRATIONS_PER_HOUR", "15")
    )
    RATE_LIMIT_PAYMENT_ORDERS_PER_HOUR = int(
        os.environ.get("RATE_LIMIT_PAYMENT_ORDERS_PER_HOUR", "20")
    )
    RATE_LIMIT_LOGINS_PER_15M = int(
        os.environ.get("RATE_LIMIT_LOGINS_PER_15M", "10")
    )
    RATE_LIMIT_OTP_PER_HOUR = int(os.environ.get("RATE_LIMIT_OTP_PER_HOUR", "10"))

    # Bootstrap admin (created only if staff_users table is empty)
    BOOTSTRAP_ADMIN_EMAIL = (
        os.environ.get("BOOTSTRAP_ADMIN_EMAIL") or "superadmin@hnnoix.example"
    ).strip().lower()
    BOOTSTRAP_ADMIN_PASSWORD = (
        os.environ.get("BOOTSTRAP_ADMIN_PASSWORD") or "ChangeMe!HNNOIX2026"
    )

    # Contact Us desk routing and data retention (Phase 4)
    CONTACT_TO_ACADEMY = os.environ.get("CONTACT_TO_ACADEMY", SUPPORT_EMAIL)
    CONTACT_TO_CONNECT = os.environ.get("CONTACT_TO_CONNECT", "connect@hnnoix.com")
    CONTACT_TO_HR = os.environ.get("CONTACT_TO_HR", "hr@hnnoix.com")
    CONTACT_RETENTION_DAYS = int(os.environ.get("CONTACT_RETENTION_DAYS", "365"))
