# HNNOIX Innovation Academy – Inventor Registration Portal (HDBI Module 2)

Production-bound registration and admin platform for **HNNOIX Innovation Academy** supporting four applicant tracks (**Junior Inventor**, **College Student**, **Faculty / Researcher**, and **Industry Professional**), Razorpay hosted checkout with signed webhook verification, role-based staff dashboards, and PostgreSQL/SQLite persistence via SQLAlchemy + Alembic.

---

## Architecture Overview

```text
hnnoix/
├── app.py                  # Flask application factory & WSGI entrypoint (Vercel compatible)
├── config.py               # Environment-driven secrets, GST, OTP, CAPTCHA & rate-limit settings
├── models.py               # SQLAlchemy ORM models (registrations, staff, audit, payments, batches, etc.)
├── db.py                   # Engine/session factory, seed data, race-safe ID sequence generator
├── schemas/
│   └── registration.py     # Pydantic v2 validation schemas (Indian mobile, DOB/class checks, GSTIN)
├── services/
│   ├── auth_service.py     # Password hashing, TOTP MFA, deny-by-default RBAC & PII masking
│   ├── audit_service.py    # Immutable audit log writer
│   ├── payment_service.py  # Razorpay order creation, HMAC verification & idempotent webhook handler
│   ├── status_machine.py   # Enforced payment & enrolment transition rules
│   ├── fee_service.py      # Coupon & GST fee calculation + registration price snapshotting
│   ├── otp_service.py      # Parent mobile & Track Registration OTP verification
│   ├── storage_service.py  # Magic-byte validated College ID card uploads
│   ├── email_service.py    # Privacy-safe transactional email dispatch (no student PII in body)
│   ├── reminder_service.py # Idempotent 1h / 24h / 72h payment reminder dispatcher
│   ├── batch_service.py    # Cohort capacity & waitlist promotion
│   ├── analytics_service.py# Live KPI & chart aggregations
│   ├── export_service.py   # Authorized CSV/XLSX exports with default PII exclusion
│   ├── rate_limit.py       # DB-backed sliding-window rate limiter
│   └── captcha_service.py  # Turnstile / hCaptcha verification
├── routes/
│   ├── public.py           # Public portal, multi-step wizard, OTP, Razorpay, /track, /privacy, /terms
│   └── admin.py            # Protected /admin shell, 8 role dashboards, /admin/api/*
├── alembic/                # Database migrations (0001 -> 0003)
├── templates/              # Restrained institutional Jinja2 templates
├── static/                 # Design-token CSS & multi-step wizard JS
└── tests/                  # Pytest unit & integration suite
```

---

## Role Permission Matrix (Deny-by-Default)

All `/admin` and `/admin/api/*` endpoints require staff authentication. Privileged roles (`Super Admin`, `Academy Admin`, `Finance User`) require **TOTP MFA**.

| Capability | Super Admin | Academy Admin | Admissions Coordinator | Finance User | Management Viewer |
| :--- | :---: | :---: | :---: | :---: | :---: |
| Overview KPIs & Charts | Yes | Yes | — | — | Yes (Aggregate only) |
| Registrations List & Detail | Yes | Yes | Yes (No gateway internals) | — (Minor PII masked) | — |
| Enrolment Status Updates | Yes | Yes | Yes | — | — |
| Finance, Waivers & Refunds | Yes | — | — | Yes (Minor PII masked) | — |
| Batches & Waitlists | Yes | Yes | — | — | — |
| Programme & Fee Config | Yes | Yes | — | — | — |
| Communications & Logs | Yes | Yes | — | — | — |
| CSV / XLSX Exports | Yes | Yes | — | Yes (Finance only) | — |
| Staff Roles & Audit Logs | Yes | — | — | — | — |

---

## Setup & Local Run

1. **Create virtual environment and install dependencies:**
   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
2. **Configure environment variables:**
   Copy `.env.example` to `.env` and fill in secrets (`SECRET_KEY`, `DATABASE_URL` for PostgreSQL or leave blank for local SQLite, `RAZORPAY_*`, etc.).
3. **Run database migrations:**
   ```powershell
   .\venv\Scripts\alembic upgrade head
   ```
4. **Run the automated test suite:**
   ```powershell
   .\venv\Scripts\pytest -v
   ```
5. **Start locally:**
   ```powershell
   $env:FLASK_ENV="development"
   $env:SESSION_COOKIE_SECURE="false"
   .\venv\Scripts\python app.py
   ```
   - Public Portal: `http://127.0.0.1:5000/`
   - Track Registration: `http://127.0.0.1:5000/track`
   - Staff Admin Login: `http://127.0.0.1:5000/admin/login` (bootstrap credentials in `.env.example` — change password & enroll TOTP MFA on first sign-in).

---

## Deployment Notes (Vercel + PostgreSQL)

1. Provision a managed PostgreSQL database (e.g., **Neon** or **Supabase**) and set `DATABASE_URL` in Vercel Project Environment Variables.
2. Set `SECRET_KEY`, `SESSION_COOKIE_SECURE=true`, `BASE_URL=https://hnnoix-registration.vercel.app`, `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET`, `CRON_SECRET`, and live CAPTCHA/OTP/Email keys.
3. Run `alembic upgrade head` against `DATABASE_URL` during release.
4. Configure Razorpay webhook pointing to `https://<your-domain>/api/webhooks/razorpay` and optional scheduled trigger pointing to `POST /api/cron/payment-reminders` (`Authorization: Bearer <CRON_SECRET>`).
