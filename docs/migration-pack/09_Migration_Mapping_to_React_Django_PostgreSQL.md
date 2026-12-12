# 09 — Migration Mapping to React + Django + PostgreSQL

> Target stack: **React (`Vite` + `TypeScript` + `React Router`)** frontend + **Django + Django REST Framework (DRF)** backend + **PostgreSQL**.

## 1. Frontend Migration Mapping

| Current Item (Flask / Jinja / Vanilla) | Target React Equivalent | Effort | Risk | Notes / Dependencies |
| :--- | :--- | :---: | :---: | :--- |
| `templates/base.html` + sticky header/footer/mobile drawer | `src/layouts/PublicLayout.tsx` + `<Outlet />` | M | Low | Preserve exact 7-item nav order, `/about` -> `/about-us` redirect, and mobile drawer accessibility |
| `templates/index.html` + comparison + FAQ | `HomePage.tsx`, `CategoryCard.tsx`, `ComparisonTable.tsx` | M | Low | Fetch active `Programme` fee ranges from `GET /api/public/programmes/` |
| `category_themes.json` + inline `<body data-theme>` styles | `src/config/categoryThemes.ts` + CSS vars wrapper (`data-theme`) | S | Low | Pure JSON->TS typed config; swap images under Vite `public/` or CDN |
| `templates/register.html` + `static/js/form.js` (3-step wizard, age, fee calc, OTP, coupon, draft) | `RegisterPage.tsx` + `react-hook-form` + `zod` + category step components | L | Medium | High business-rule surface (`Junior` DOB/class matrix, `Faculty` ID/domain, `Pro` GSTIN). Must keep zero drift vs DRF serializers |
| `templates/payment.html` + `confirmation.html` | `PaymentPage.tsx` + `ConfirmationPage.tsx` | M | Medium | Load `checkout.razorpay.com/v1/checkout.js` dynamically via hook; verify via DRF `POST /api/payments/verify/` |
| `templates/track.html` + `receipt.html` | `TrackPage.tsx` + `ReceiptPage.tsx` (CSS `@media print`) | M | Low | Protect `/api/track/receipt/:id/` with verified track session/token |
| `templates/about.html`, `about_ceo.html`, `awards.html`, `contact.html`, policies | Info pages consuming typed JSON (`src/content/*.json`) + `POST /api/contact/` | M | Low | Keep `AboutUs`, `AboutCeo` (69+ filterable events, 3D flip tiles, timeline), `Awards` (dual marquee, lightbox) |
| `static/js/motion.js` + `motion.css` + `_lightbox.html` + `_marquee.html` | Custom React hooks (`usePrefersReducedMotion`, `useScrollProgress`) + `LightboxModal.tsx` + `MarqueeStrip.tsx` | M | Medium | Fix `axe` WCAG contrast scan race (`opacity: 0` initial reveal shouldn't trap axe; wait/use `prefers-reduced-motion` friendly visibility) |
| `templates/_admin_shell.html` + 10 admin templates | `AdminLayout.tsx` + `src/pages/admin/*` (React Router protected routes) | L | Medium | Replace HTML form reloads with REST pagination/sorting/filtering (`TanStack Table` or typed custom table) |
| Google Fonts CDN (`fonts.googleapis.com`) | `@fontsource/ibm-plex-sans`, `@fontsource/source-serif-4`, `@fontsource/ibm-plex-mono` | S | Low | Eliminates offline/DNS console errors (`test_qa_13_1`) |

---

## 2. Backend & Business Logic Mapping

| Current Item (Flask) | Target Django + DRF Equivalent | Effort | Risk | Notes / Gaps to Fix During Port |
| :--- | :--- | :---: | :---: | :--- |
| `app.py` + `routes/public.py` + `routes/admin.py` | Django apps: `core`, `accounts`, `registrations`, `finance`, `comms` + DRF `APIView` / `ViewSet` | L | Medium | Return structured JSON across all `/api/*` & `/admin/api/*` endpoints; remove server HTML rendering |
| `schemas/registration.py` (Pydantic v2) | DRF `Serializer` classes (or share Pydantic inside DRF views) | M | Medium | Tighten email regex/max-length (`<=180`), prevent inactive programme `500` -> return `400` |
| `db.generate_registration_id` | Django `@transaction.atomic` + `RegistrationSequence.objects.select_for_update()` | S | High | Test under `100`–`1,000` concurrent PostgreSQL connections |
| `services/payment_service.py` | `finance/services/razorpay.py` + DRF `WebhookView` | M | **High** | Add `select_for_update()` on `PaymentOrder`/`Registration`, validate `amount_paise` & `currency` in webhook payload, log invalid webhook signatures to `AuditLog` |
| `services/status_machine.py` | Domain service / model transition validator (`clean()` + atomic service) | S | Medium | Ensure DRF status API and bulk confirm share one service (including waitlist promotion rule) |
| `services/fee_service.py` & `batch_service.py` & `analytics_service.py` | Django ORM aggregation (`Count`, `Sum`, `Case/When`) instead of full-table Python loops | M | Medium | Eliminates O(N) memory growth (`test_qa_14_1`) & replaces JSON string scans with indexed PostgreSQL queries |
| `services/export_service.py` | DRF `StreamingHttpResponse` / `HttpResponse` with formula-injection `_safe_cell` | S | Low | Keep default PII exclusion + `AuditLog` entry |
| `routes/public.py:L1066` (`/api/cron/payment-reminders`) | Django management command (`send_payment_reminders`) + Celery Beat / EventBridge / Cloud Scheduler | S | Medium | Also retry `EmailLog` entries where `status == "failed"` (`test_qa_11_2`) |
| Missing `/health` endpoint | `GET /api/health/` (checks DB `SELECT 1`) | S | Low | Required for load balancer / PaaS readiness probes (`test_qa_15_1`) |

---

## 3. Database, Auth, Integrations & Storage Mapping

| Current Item | Target Equivalent | Effort | Risk | Notes |
| :--- | :--- | :---: | :---: | :--- |
| SQLAlchemy `models.py` (`20` tables) + Alembic `0001`–`0004` | Django ORM models + clean initial Django migration (`0001_initial`) + ETL script from existing DB | L | High | Normalize `Registration.created_at`/`updated_at` strings to `timestamptz`; convert `form_data` to `JSONField` (`jsonb`); enforce real `ForeignKey`s (`to_field="registration_id"` or PK) |
| `flask_session` + `werkzeug.security` + `pyotp` | Django `AbstractBaseUser` + `SessionAuthentication` (HttpOnly cookie + CSRF) or `SimpleJWT` + `pyotp` with TOTP replay cache | M | High | Store `last_used_totp_step` (or cache key) on `StaffUser` to block 30s replay (`test_qa_6_4`) |
| Local `uploads/` (`/tmp/hnnoix_uploads` on Vercel) | `django-storages` + **S3 / Cloudflare R2 / Supabase Storage** (private bucket + signed admin download) | M | **High** | Mandatory so uploaded College ID cards are not lost on serverless/container restarts |
| `services/otp_service.py` (`sandbox` only) | Integrate live SMS/WhatsApp provider (MSG91 / Twilio / Kaleyra) behind existing OTP service interface | M | Medium | Keep HMAC-SHA256 OTP hashing & attempt throttling; disable `sandbox_code` leak when `DEBUG=False` |
| `services/rate_limit.py` (SQL table) | `django-ratelimit` / DRF `ScopedRateThrottle` backed by **Redis** (or Postgres fallback) | S | Low | Reduces write amplification on PostgreSQL |
| Security Headers | `django.middleware.security.SecurityMiddleware` + `django-csp` + `django-cors-headers` | S | Low | Adds `nosniff`, `X-Frame-Options: DENY`, `HSTS`, `CSP`, strict CORS allowlist (`React` origin only) |

---

## 4. Vercel Hosting Warning & Recommended Target Deployment

> **Critical Architectural Finding:** The current Flask app uses Vercel for both SSR and `/tmp` fallback DB/uploads, which breaks persistence (`test_qa_15_2`). **Django + DRF should NOT be deployed as ephemeral serverless functions with local `/tmp` storage.**

| Deployment Tier | Current Setup | Recommended Target Setup |
| :--- | :--- | :--- |
| **Frontend (React SPA)** | Coupled inside Flask Jinja templates on Vercel | **Vercel** / Cloudflare Pages / Netlify static Vite build (`dist/`), calling backend via HTTPS API (`VITE_API_BASE_URL`) |
| **Backend (Django + DRF)** | Vercel Python WSGI (`app.py`) | **Render / Railway / Fly.io / AWS ECS or EC2 / DigitalOcean App Platform** running persistent `gunicorn` workers behind TLS |
| **Database** | SQLite locally; Postgres optional via `DATABASE_URL` | Managed **PostgreSQL 16** (Supabase, Neon, RDS, or Render Postgres) with `CONN_MAX_AGE` / PgBouncer |
| **Media / ID Uploads** | Ephemeral `/tmp/hnnoix_uploads` or local `./uploads` | **S3 / Cloudflare R2 / Supabase Storage** (private ACL, proxied via Django permission check) |
| **Background Cron** | Manual external hit to `/api/cron/payment-reminders` | Celery Beat / Render Cron Job / Cloud Scheduler executing `python manage.py send_payment_reminders` + cleanup jobs |

---

## 5. Proposed Split Monorepo Folder Structure

```text
hnnoix-platform/
├── frontend/                           # Vite + React + TypeScript + React Router
│   ├── public/                         # Local WebP/PNG assets, video loop, CREDITS.md
│   ├── src/
│   │   ├── api/                        # Typed fetch/axios client with CSRF/Auth interceptors
│   │   ├── config/                     # categoryThemes.ts, routes.ts
│   │   ├── content/                    # about.json, about_ceo.json, awards.json, contact.json
│   │   ├── components/                 # Shared UI, forms, charts, lightbox, marquee
│   │   ├── layouts/                    # PublicLayout.tsx, AdminLayout.tsx
│   │   └── pages/                      # Public, Registration funnel, Track, Info, Admin dashboards
│   ├── package.json
│   └── vite.config.ts
├── backend/                            # Django 5 + Django REST Framework + PostgreSQL
│   ├── manage.py
│   ├── config/                         # settings/{base,dev,prod}.py, urls.py, wsgi.py
│   ├── apps/
│   │   ├── accounts/                   # StaffUser, RBAC permissions, TOTP MFA (replay-safe), AuditLog
│   │   ├── registrations/              # Programme, Batch, Registration, Sequence IDs, Drafts, Docs
│   │   ├── finance/                    # Razorpay orders, WebhookView (for_update + amount check), Waivers, Refunds, Coupons
│   │   └── comms/                      # OTPChallenges, EmailTemplates/Logs, ContactMessages, PolicySettings
│   ├── requirements/                   # base.txt, dev.txt
│   └── tests/                          # pytest-django API, concurrency, security & webhook tests
└── docker-compose.yml                  # Local Postgres + Redis + Backend + Vite dev parity
```
