# 02 — Architecture and Folder Structure

## 1. Repository Folder Tree (Depth 2–3)

```text
hnnoix/
├── app.py                              # Flask app factory (create_app), CSRF setup, context processor & WSGI `app`
├── config.py                           # Env-driven Config class (DB URL resolution, cookies, GST, Razorpay, OTP, rate limits)
├── models.py                           # 20 SQLAlchemy ORM models (registrations, staff, payments, audit, batches, contact)
├── db.py                               # SQLAlchemy engine/session factory, init_db() seeders, race-safe ID sequence generator
├── category_themes.json                # Single config for 4 category themes (colors, hero/card/gallery assets, hints)
├── category_themes.py                  # Cached JSON loader (load_category_themes, get_category_theme)
├── content_loader.py                   # Cached JSON loader for institutional pages (site, about, about_ceo, awards, contact)
├── pytest.ini                          # Pytest root & testpath configuration
├── requirements.txt                    # Python dependencies (Flask, SQLAlchemy, Alembic, Pydantic, PyOTP, openpyxl, pytest)
├── alembic.ini                         # Alembic migration CLI config
├── .env.example                        # Template of 33 environment variables (values masked/placeholders)
├── README.md                           # Project overview, RBAC matrix, and local/Vercel runbook
├── hnnoix.db                           # Local SQLite development database (NOT for production)
├── alembic/
│   ├── env.py                          # Reads Config.get_database_url() and Base.metadata
│   └── versions/                       # 4 sequential migrations (0001_phase1 -> 0004_contact_messages)
├── content/
│   ├── about.json                      # Copy & stats for /about-us
│   ├── about_ceo.json                  # Bio, timeline, credentials & 69+ events data for /about-ceo
│   ├── awards.json                     # Gallery, media clippings & highlights for /awards
│   ├── contact.json                    # Inquiry desks, offices & validation settings for /contact
│   └── site.json                       # Brand metadata & nav config
├── routes/
│   ├── public.py                       # 24 public HTML + JSON API routes (home, register, OTP, checkout, webhook, track, cron)
│   └── admin.py                        # 30 protected /admin HTML + JSON API routes (login, MFA, 8 dashboards, inbox, exports)
├── schemas/
│   └── registration.py                 # Pydantic v2 validation schemas & domain constants for all 4 categories
├── services/
│   ├── analytics_service.py            # Live KPI & bar-chart dataset aggregation for Overview dashboard
│   ├── audit_service.py                # Immutable AuditLog append helper & X-Forwarded-For IP extractor
│   ├── auth_service.py                 # TOTP MFA helpers, 5-role RBAC matrix, @require_permission, minor PII masking
│   ├── batch_service.py                # Batch occupancy counter & waitlist auto/manual promotion
│   ├── captcha_service.py              # Cloudflare Turnstile & hCaptcha server-side token verifier
│   ├── email_service.py                # Resend API / sandbox email dispatcher + EmailLog writer (privacy-safe)
│   ├── export_service.py               # Formula-injection-safe CSV & XLSX export builders
│   ├── fee_service.py                  # Coupon discount & GST (inclusive/exclusive) calculator
│   ├── otp_service.py                  # HMAC-SHA256 hashed 6-digit OTP generator & verifier (10-min TTL, 5 max attempts)
│   ├── payment_service.py              # Razorpay order API, checkout HMAC check & idempotent webhook processor
│   ├── rate_limit.py                   # DB-backed sliding-window rate limiter (`rate_limit_hits` table)
│   ├── reminder_service.py             # Idempotent 1h/24h/72h unpaid registration reminder dispatcher
│   ├── status_machine.py               # Enforced enrolment & payment state transitions + Paid/Waiver rule
│   └── storage_service.py              # Magic-byte validated ID card upload saver (local disk / `/tmp`)
├── templates/
│   ├── base.html                       # Shared HTML shell (sticky nav, footer, CSS tokens, mobile menu & back-button JS)
│   ├── _admin_shell.html               # Protected admin sidebar + topbar shell extending base.html
│   ├── _back_btn.html / _category_back_btn.html / _icons.html / _lightbox.html / _marquee.html  # Reusable Jinja partials/macros
│   ├── emails/                         # 5 transactional HTML email templates
│   └── *.html                          # 25 public, policy, registration, payment, track & admin page templates
├── static/
│   ├── css/                            # `style.css` (design tokens + responsive layout) & `motion.css`
│   ├── js/                             # `form.js` (wizard + OTP + coupon + draft) & `motion.js` (scroll, video, lightbox, 3D tilt)
│   ├── video/                          # Home hero ambient loop (`hnnoix-hero.webm`, `hnnoix-hero.mp4`)
│   └── images/                         # `CREDITS.md` + local WebP/PNG assets in `brand/`, `about/`, `awards/`, `events/`, `categories/`
└── tests/                              # 23 test files (functional suites + 15 QA audit modules)
```

---

## 2. Component Architecture Diagram

```mermaid
flowchart LR
    Browser["Browser Client<br/>(HTML/CSS + form.js + motion.js)"] -->|HTTPS / Cookies + CSRF| FlaskApp["Flask WSGI App (`app.py`)<br/>CSRFProtect + Context Processor"]

    subgraph Routes["Flask Blueprints (`routes/`)"]
        PublicBP["`public_bp` (`routes/public.py`)<br/>Public pages, Wizard, OTP, Checkout, Webhook, Cron"]
        AdminBP["`admin_bp` (`routes/admin.py`)<br/>Login, TOTP MFA, 8 Dashboards, JSON APIs"]
    end

    FlaskApp --> PublicBP
    FlaskApp --> AdminBP

    subgraph Services["Domain Services (`services/` & `schemas/`)"]
        Schemas["Pydantic (`schemas/registration.py`)"]
        Auth["`auth_service` & `audit_service`"]
        Payment["`payment_service` & `fee_service` & `status_machine`"]
        Comms["`otp_service`, `email_service`, `reminder_service`"]
        Ops["`batch_service`, `analytics_service`, `export_service`, `storage_service`"]
        Guard["`rate_limit`, `captcha_service`"]
    end

    PublicBP --> Schemas & Payment & Comms & Guard & Ops
    AdminBP --> Auth & Payment & Comms & Ops & Guard

    Services --> ORM["SQLAlchemy 2 ORM (`models.py`, `db.py`)"]
    ORM --> DB[("SQLite (`hnnoix.db` / `/tmp`)<br/>or PostgreSQL (`DATABASE_URL`)")]

    Payment -->|HTTPS + Basic Auth| Razorpay["Razorpay Orders API"]
    Razorpay -->|Signed POST Webhook| PublicBP
    Comms -->|HTTPS + Bearer| Resend["Resend Email API"]
    Guard -->|HTTPS POST| Captcha["Turnstile / hCaptcha"]
    Ops -->|Local FS / `/tmp`| Uploads["Uploaded ID Docs"]
```

---

## 3. Request Lifecycle & State Placement

### 3.1 Server-Side vs Client-Side Execution

| Concern | Where It Runs Today | Files |
| :--- | :--- | :--- |
| **HTML Rendering** | **100% Server-Rendered (SSR)** via Flask + Jinja2 on every route. There is no client-side SPA router. | `routes/public.py`, `routes/admin.py`, `templates/` |
| **Page Copy & Themes** | Loaded from local JSON files (`content/*.json`, `category_themes.json`) with `@lru_cache` in Python. | `content_loader.py`, `category_themes.py` |
| **Multi-Step Wizard & Live Review** | Client-side DOM step switching (`form.js`) validates inputs inline before final HTML `POST` to `/register/<category>`, where Pydantic re-validates authoritatively. | `static/js/form.js`, `schemas/registration.py` |
| **Motion, Lightbox & Event Filters** | Client-side DOM enhancement (`motion.js` on `/`, `/about-us`, `/about-ceo`, `/awards`; inline `<script>` on `/about-ceo` and `/awards` for filter chips). | `static/js/motion.js`, `templates/about_ceo.html`, `templates/awards.html` |
| **Payment Checkout Modal** | Razorpay Hosted Checkout (`https://checkout.razorpay.com/v1/checkout.js`) opened in browser; verification sent to `POST /api/payments/verify` and asynchronously via Razorpay webhook `POST /api/webhooks/razorpay`. | `templates/payment.html`, `routes/public.py:L793-L879` |

### 3.2 Registration Request Flow (Sequence Diagram)

```mermaid
sequenceDiagram
    actor User
    participant JS as Browser (`form.js`)
    participant Flask as `routes/public.py`
    participant Guard as RateLimit / Captcha / OTP
    participant Schema as Pydantic (`schemas/registration.py`)
    participant DB as SQLAlchemy (`db.py` / DB)
    participant Mail as `email_service`

    User->>JS: Fills Step 1–2, verifies Parent OTP (`/api/otp/send`, `/api/otp/verify`)
    User->>JS: Applies optional coupon (`/api/coupons/validate`) or saves draft (`/api/drafts/save`)
    User->>JS: Submits Step 3 (`POST /register/<category>`)
    JS->>Flask: Multipart/form-data + CSRF token
    Flask->>Guard: `check_rate_limit("register")` + `verify_captcha()`
    Flask->>Schema: `validate_registration_payload(category, form)`
    Flask->>DB: Verify OTP (if Junior) + check ID file magic bytes + calc fee snapshot
    Flask->>DB: `generate_registration_id()` (atomic sequence increment) + insert `Registration`
    Flask->>Mail: `send_registration_email("registration_received")` (no student PII in email)
    Flask-->>User: HTTP 302 Redirect -> `/payment/<registration_id>`
```

### 3.3 Where State Lives

| State Type | Storage Location | Lifetime / Notes |
| :--- | :--- | :--- |
| **CSRF Token** | Signed Flask session cookie (`HttpOnly`, `SameSite=Lax`, `Secure` configurable) + `<meta name="csrf-token">` | Per browser session |
| **Staff Login & MFA State** | Signed Flask cookie (`staff_user_id`, `pending_mfa_user_id`, `mfa_verified`) | Per session; `SESSION_PERMANENT=False` (`config.py:L25`) |
| **Track Portal Unlocked ID** | Signed Flask cookie (`tracked_registration_id`) | Set after OTP verified on `/api/track/verify` (`routes/public.py:L1018`) |
| **Registration Save-and-Resume Drafts** | **Database (`registration_drafts`)** via `/api/drafts/save` returning `?draft=<token>` URL | Note: `form.js:L8` comment mentions `localStorage`, **but `localStorage` is NOT actually used in JS code** — drafts are server-DB only. |
| **Registrations, Payments, OTPs, Rate Limits, Audit Logs** | Database (`hnnoix.db` locally; PostgreSQL via `DATABASE_URL` in prod; ephemeral `/tmp/hnnoix.db` on Vercel if Postgres unset) | Persistent in PostgreSQL / local file |
| **Uploaded ID Cards** | Filesystem (`UPLOAD_FOLDER` = local `./uploads` or `/tmp/hnnoix_uploads` on Vercel) + metadata in `registration_documents` | Ephemeral if hosted on Vercel serverless |
| **Hero Video Play/Pause & Lightbox State** | In-memory JS variables during page visit | Reset on reload |

---

## 4. Entry Points, Settings Loading & Scheduled Jobs

- **Web WSGI Entry Point:** `app.py` executes `app = create_app()` at import time (`app.py:L56`). `create_app()` registers `public_bp` and `admin_bp`, initializes `CSRFProtect` (exempting `/api/webhooks/razorpay` and `/api/cron/payment-reminders` at `app.py:L31-L32`), injects brand globals via `@application.context_processor`, and runs `init_db()` at startup (`app.py:L50-L51`) plus `ensure_db()` in `@application.before_request`.
- **Alembic CLI Entry Point:** `alembic/env.py` inserts repo root on `sys.path`, loads `Config.get_database_url()`, and binds `models.Base.metadata`.
- **Settings Loading:** `config.py` reads `os.environ` at class-definition/import time (`class Config`). No `.env` loader (like `python-dotenv`) is installed; locally `.env` variables must be exported into the shell or Vercel environment before startup.
- **Background Jobs / Cron:** None run inside Flask. Payment reminders (`1h`, `24h`, `72h`) are triggered externally by calling `POST /api/cron/payment-reminders` with `Authorization: Bearer <CRON_SECRET>` or `X-Cron-Secret: <CRON_SECRET>` (`routes/public.py:L1066-L1084`).
- **Scheduled Cleanup Missing:** `contact_messages` retention (`CONTACT_RETENTION_DAYS=365` in `config.py:L137`), expired `otp_challenges`, and abandoned `registration_drafts` have no automated purge cron implemented yet.
