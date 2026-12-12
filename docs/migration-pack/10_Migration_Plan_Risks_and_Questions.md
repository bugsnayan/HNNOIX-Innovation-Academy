# 10 — Migration Plan, Risks and Open Questions

## 1. Phased Migration Plan

| Phase | Scope & Deliverables | Exit Criteria |
| :--- | :--- | :--- |
| **Phase 0: Pre-Migration Prep & Alignment** | Freeze Flask schema changes; inventory live Vercel env vars and production DB state; resolve PO open questions (SMS OTP vendor, object storage, TBC copy); fix critical Alembic drift & split `requirements-dev.txt` if Flask continues in interim. | Clean PostgreSQL schema blueprint approved; live env/DB inventory confirmed. |
| **Phase 1: Backend Foundation (Django + DRF + PostgreSQL)** | Scaffold Django apps (`accounts`, `registrations`, `finance`, `comms`), port 20 models with proper FKs/JSONField/`timestamptz`, build `GET /api/health/`, auth + replay-safe TOTP MFA + 5-role RBAC + `AuditLog`, atomic `generate_registration_id()`, security headers/CORS. | `pytest-django` passes auth/RBAC/audit/ID concurrency (`100`–`1,000` threads) tests against PostgreSQL. |
| **Phase 2: Payments, Public APIs & React Public Portal** | Implement Pydantic/DRF registration serializers (fixing email regex/length & inactive programme `400`), OTP SMS adapter, coupons/GST calculator, Razorpay order/verify/webhook (`select_for_update` + amount/currency check + failed sig audit log), Resend email/retryable cron command, S3/R2 ID uploads. Build Vite React public pages (`/`, `/about-us`, `/about-ceo`, `/awards`, `/contact`, `/terms`, `/privacy`, `/refund-policy`, `/register/:category`, `/payment/:id`, `/confirmation/:id`, `/track`, `/track/receipt/:id`). | End-to-end Playwright suite passes across all 4 categories, Razorpay test mode webhooks, `/track` OTP, self-hosted fonts, and WCAG 2.1 AA (`axe`). |
| **Phase 3: React Admin Portal & Data ETL** | Build React admin dashboards (`Overview`, `Registrations`, `Detail`, `Finance`, `Batches`, `Programmes`, `Communications`, `Messages`, `Staff`, `Audit Logs`) backed by SQL-level pagination & ORM aggregations. Write and dry-run PostgreSQL ETL script normalizing `Registration` string timestamps and preserving `registration_sequences` counters. | All 8 admin dashboards & CSV/XLSX exports match existing RBAC redaction rules; dry-run ETL passes row-count & constraint checksums. |
| **Phase 4: Parallel Run, Security Audit & Cutover** | Run `pip-audit` & `npm audit` in CI; configure Vercel static hosting (React) + persistent Django PaaS + managed PostgreSQL + S3/R2 + Cron; switch Razorpay webhook URL; run smoke tests on live custom domain; keep `/about` 301 redirect and preserve all existing registration URLs. | Zero critical CVEs, `/api/health/` green, Razorpay signed webhook verified in production, legacy Flask app retired after read-only grace window. |

---

## 2. Top Migration Risks & Mitigations

| # | Risk | Severity | Mitigation |
| :-: | :--- | :---: | :--- |
| 1 | **Payment Race Condition & Missing Webhook Amount Check (`services/payment_service.py`)** | **Critical** | Two simultaneous callbacks (browser `/api/payments/verify` + Razorpay webhook) caused double `payment_confirmed` audit entries (`test_qa_4_4`), and webhooks skip amount/currency verification (`test_qa_4_2`). Use `select_for_update()` on `PaymentOrder`/`Registration`, assert `amount_paise == order.amount_paise` and `currency == "INR"`, and log invalid signatures to `AuditLog`. |
| 2 | **Schema Drift & Legacy String Dates (`models.py`, `alembic/versions/`)** | **High** | Current DB mixes `create_all()`, string timestamps on `registrations`, JSON text blobs, and logical `registration_id` references without DB FKs (`test_qa_10_1`). Create clean Django migrations on PostgreSQL and run an explicit idempotent ETL conversion script with row/checksum validation. |
| 3 | **Ephemeral `/tmp` Storage on Vercel (`config.py`)** | **High** | Currently Vercel without `DATABASE_URL` falls back to `/tmp/hnnoix.db` (`test_qa_15_2`), and `UPLOAD_FOLDER` uses `/tmp/hnnoix_uploads`. Require mandatory managed PostgreSQL + S3/R2 object storage and host Django on a persistent WSGI/ASGI container service (Render/Fly/AWS/Railway). |
| 4 | **Validation Drift Between React Wizard & Django Serializers** | **Medium** | Current JS (`form.js`) duplicates Pydantic validation rules (`schemas/registration.py`). Define canonical validation rules/constants once (e.g., expose `/api/public/config/` metadata + shared test fixtures testing both UI and API). |
| 5 | **TOTP MFA Replay, Missing Security Headers & Live SMS OTP Gap** | **Medium** | Enforce TOTP single-use step tracking (`test_qa_6_4`), enable Django `SecurityMiddleware` + CSP + strict CORS (`test_qa_9_4`), and integrate a real SMS provider before disabling `OTP_PROVIDER=sandbox`. |

---

## 3. Recommended Pre-Migration Quick Fixes (If Current Flask Portal Remains Live During Transition)

1. Verify `DATABASE_URL` (PostgreSQL) and persistent `SECRET_KEY` are actively set in Vercel Production env vars today (`Unknown` from repo).
2. Remove the hardcoded fallback password (`BOOTSTRAP_ADMIN_PASSWORD`) in `config.py:L130` and replace with an explicit error if unset when seeding.
3. Patch the 4 critical backend defects already proven by the local QA suite: webhook amount/currency validation + failed-sig `AuditLog`, row locking in `mark_order_paid_from_verification()`, `EMAIL_REGEX` + max-length check, and graceful `400`/`404` when a `Programme` row is inactive.

---

## 4. Product Owner Open Questions

1. **Production Database & Vercel Inventory:** Which PostgreSQL provider (Neon / Supabase / other) is currently wired to `hnnoix-registration.vercel.app`, how many live registrations exist, and have any College ID files been uploaded to ephemeral `/tmp`?
2. **OTP Delivery Channel:** Which live SMS/WhatsApp provider (e.g., MSG91, Kaleyra, Twilio, Gupshup) will replace `OTP_PROVIDER=sandbox` for Junior parent mobile verification and `/track`?
3. **File Storage Provider:** Should uploaded College ID cards migrate to AWS S3, Cloudflare R2, or Supabase Storage? Is `COLLEGE_ID_UPLOAD_REQUIRED` staying `false` or switching to `true`?
4. **GST & Tax Treatment:** Confirm `GST_RATE_PERCENT=18` and `GST_TREATMENT=inclusive` vs `exclusive` for production invoicing and Razorpay receipts.
5. **TBC Institutional Content (`15` items):** Please supply confirmed text/dates for the CEO `Education and Qualifications` section (`1` item), `6` undated event milestones in `content/about_ceo.json`, and `8` gallery captions in `content/awards.json`.
6. **Data Retention & Cleanup:** Should `CONTACT_RETENTION_DAYS=365`, expired `otp_challenges`, and abandoned `registration_drafts` be auto-purged by a scheduled job in Django?
7. **Auth Strategy:** Should the React frontend authenticate staff using Django `HttpOnly` session cookies + CSRF (same-site subdomain) or JWT access/refresh tokens?
