# 00 — Executive Summary & Documentation Pack Index

> **Prepared for:** HNNOIX Migration Engineering Team (Target: **React [Vite + TypeScript + React Router] + Django + DRF + PostgreSQL**)
> **Audit Mode:** Strictly read-only inspection of `c:\Users\nayan\OneDrive\Desktop\hnnoix`

---

## 1. Documentation Pack Index

| Document | Contents |
| :--- | :--- |
| [`00_README_and_Summary.md`](./00_README_and_Summary.md) | Executive summary, condensed stack table, top 10 findings, top 5 risks, first step |
| [`01_Tech_Stack_Inventory.md`](./01_Tech_Stack_Inventory.md) | Languages, frameworks, dependencies (`requirements.txt` & `venv`), build/CI gaps, Vercel runtime notes |
| [`02_Architecture_and_Folder_Structure.md`](./02_Architecture_and_Folder_Structure.md) | Folder tree, component & sequence Mermaid diagrams, SSR vs client split, state & cron lifecycle |
| [`03_Pages_Routes_and_UI_Inventory.md`](./03_Pages_Routes_and_UI_Inventory.md) | All public & admin pages, shared UI components, redirects/404s, proposed React component tree |
| [`04_Backend_API_and_Business_Logic.md`](./04_Backend_API_and_Business_Logic.md) | All 54 app endpoints, Pydantic rules, atomic ID sequence, payment & enrolment state machines |
| [`05_Database_Schema_and_Data.md`](./05_Database_Schema_and_Data.md) | All 20 tables + ER Mermaid diagram, Alembic history & drift, SQLite->PostgreSQL risks, Django models |
| [`06_Integrations_and_Configuration.md`](./06_Integrations_and_Configuration.md) | Razorpay, Resend, Sandbox OTP, Turnstile/hCaptcha, 33+ env vars (masked), local media/CREDITS |
| [`07_Frontend_Design_System_and_Motion.md`](./07_Frontend_Design_System_and_Motion.md) | CSS tokens, 4 category themes, responsive grids, `form.js`/`motion.js`, `To be confirmed` inventory |
| [`08_Security_Testing_and_Quality.md`](./08_Security_Testing_and_Quality.md) | RBAC/MFA/CSRF/headers/PII audit, test suite run (`205 passed, 24 failed`), coverage & tech debt |
| [`09_Migration_Mapping_to_React_Django_PostgreSQL.md`](./09_Migration_Mapping_to_React_Django_PostgreSQL.md) | Item-by-item migration mapping tables, effort/risk ratings, Vercel warning, target monorepo tree |
| [`10_Migration_Plan_Risks_and_Questions.md`](./10_Migration_Plan_Risks_and_Questions.md) | 5-phase migration plan, top risks & mitigations, pre-migration quick wins, PO open questions |
| [`11_Glossary_and_Commands.md`](./11_Glossary_and_Commands.md) | Domain glossary and exact PowerShell setup, migration, server, test & audit commands |

---

## 2. One-Page Current vs Target Stack

| Layer | Current Technology (Verified) | Target Technology |
| :--- | :--- | :--- |
| **Backend & API** | Python `3.13.0`, Flask `3.1.3`, Flask-WTF `1.3.0`, Pydantic `2.14.4` | Django + Django REST Framework (DRF) |
| **Database & ORM** | SQLAlchemy `2.1.10`, Alembic `1.20.1`, SQLite (`hnnoix.db`) / `psycopg 3.3.10` | Django ORM + PostgreSQL 16 (`JSONField`, `timestamptz`, FKs) |
| **Frontend & UI** | Server-rendered Jinja2 (`35` templates), vanilla CSS (`85 KB`), vanilla JS (`45 KB`) | React + Vite + TypeScript + React Router (SPA) |
| **Auth & Security** | Signed `flask_session` cookie, `werkzeug.security`, `PyOTP 2.12.4`, DB rate limiter | Django Auth / Session or JWT, `pyotp` + replay cache, Redis throttling, Security Headers/CORS |
| **Payments & Comms** | Razorpay REST + Checkout JS + webhook; Resend API / sandbox; **sandbox-only** SMS OTP | Razorpay (row-locked + amount-checked webhooks); Resend; **live SMS OTP provider**; S3/R2 uploads |
| **Hosting** | Vercel Python WSGI (`app.py`), no `vercel.json` or CI pipeline | Static React host (Vercel/CDN) + Persistent Django PaaS + Managed PostgreSQL |

---

## 3. Top 10 Audit Findings

1. **Solid Core Domain Design:** The 4-track registration workflow (`Junior`, `College`, `Faculty`, `Professional`), price snapshotting, versioned `Programme` fees, atomic `registration_sequences` IDs (`HNX-JR/CS/FR/IP-####`), 5-role RBAC with minor PII masking, and 8 admin consoles are well-structured and cleanly separated into `routes/`, `schemas/`, and `services/`.
2. **Zero Frontend JS Bundler / Zero 3D Library:** Today's frontend uses pure CSS (`68.6 KB` + `16.4 KB`) and vanilla JS (`29.8 KB` + `15.2 KB`). The earlier 3D globe canvas was completely removed; institutional pages rely on CSS transitions, `IntersectionObserver`, and lightweight inline SVG icons.
3. **Critical Payment Settlement Race & Webhook Gaps:** `test_qa_4_4` shows concurrent `/api/payments/verify` + webhook calls can emit duplicate `payment_confirmed` audit entries (no row lock), `test_qa_4_2` shows webhooks ignore payload `amount`/`currency` mismatches, and `test_qa_4_1` shows tampered webhook signatures return `401` without logging to `AuditLog`.
4. **Vercel Ephemeral Storage Coupling (`config.py`, `app.py`):** If `DATABASE_URL` is unset under `VERCEL=1`, the app silently falls back to `/tmp/hnnoix.db`, and College ID uploads save to `/tmp/hnnoix_uploads`. Django migration MUST decouple media storage to S3/R2/Supabase Storage and run Django on persistent compute rather than ephemeral serverless functions.
5. **Alembic & Schema Integrity Drift:** Local `hnnoix.db` reports `alembic_version = 0003_phase3_admin_dashboards` while already holding `contact_messages` from `0004` (due to runtime `create_all()`). Additionally, `alembic check` (`test_qa_10_1`) detects missing DB-level `FK`/`index`/`unique` constraints on `registrations.batch_id` and `receipt_number`, and `registrations.created_at` stores strings instead of timestamps.
6. **SMS OTP Is Sandbox-Only:** `services/otp_service.py` hashes OTPs securely with HMAC-SHA256, but only implements `OTP_PROVIDER=sandbox` (returning `sandbox_code` in JSON responses) — no real SMS gateway is wired yet.
7. **24 Open QA Test Failures (Out of 229 Tests):** All core feature suites passed (`205 passed`), while `24` QA red-team checks (`tests/test_qa_*.py`) expose real gaps: permissive email length/`..` validation, `500` error when a programme is deactivated, TOTP replay within 30s, skipped retries on failed reminder emails, missing HTTP security headers (`nosniff`, `X-Frame-Options`, `CSP`), missing `/health` endpoint, and axe contrast scan failure mid-`reveal-up` CSS fade.
8. **Dependency Hygiene & Unused Packages:** `pytest` is bundled in production `requirements.txt`, whereas `playwright` and `axe-playwright-python` used by tests are missing from `requirements.txt`. `flask-cors` and `Flask-Login` are installed in `venv` but unused.
9. **O(N) In-Memory Queries in Admin:** `state` filtering (`routes/admin.py:L482`) and `analytics_service.py` load registrations into Python to parse `form_data` JSON per row rather than querying PostgreSQL `jsonb`.
10. **Self-Contained Content & Media Assets:** Institutional copy (`content/*.json`), category themes (`category_themes.json`), and ~108 local WebP/PNG/MP4/WebM assets (`static/images/CREDITS.md`) are already locally hosted and cleanly structured for React import — with `15` marked `"To be confirmed"` items awaiting stakeholder input.

---

## 4. Top 5 Migration Risks & Recommended First Step

- **Top 5 Risks:** (1) Payment concurrency & webhook amount/currency mismatch; (2) Schema drift & string-timestamp ETL into PostgreSQL; (3) Ephemeral disk/DB on serverless if Django+uploads aren't placed on persistent infrastructure + object storage; (4) Validation rule drift between React forms and DRF serializers; (5) Launching without live SMS OTP, security headers/CSP, and TOTP replay protection.
- **Recommended First Step:** Gather the **Unverified / Production Items** below, settle the PO open questions in `10_Migration_Plan_Risks_and_Questions.md`, and stand up the **Phase 1 PostgreSQL + Django skeleton** (`accounts`, `registrations`, `finance`, `comms` + `/api/health/`) with atomic sequence locking and hardened Razorpay webhook tests before writing React UI screens.

---

## 5. Unverified / Unknown Items (Out of Local Repo Scope)

| Item | Why Unknown | Needed to Verify |
| :--- | :--- | :--- |
| Live Vercel env vars, active `DATABASE_URL`, custom domains & Cron config | Stored in Vercel dashboard, not in git | Read-only export / screenshot from Vercel Project Settings |
| Production PostgreSQL row counts & whether live records exist | Local audit inspected only `hnnoix.db` (`4` demo rows) | Read-only query on staging/production PostgreSQL |
| Latest PyPI versions & `pip-audit` CVEs | Audit environment has no outbound internet (`pypi.org` unreachable) | Run `pip-audit -r requirements.txt` in online CI |
| Live Lighthouse Mobile / Desktop performance scores | Offline environment + no live production run | Run Lighthouse CLI against staging/live URL |
| Production Razorpay webhook delivery logs & Resend domain DNS (SPF/DKIM) | External SaaS dashboards | Verify in Razorpay & Resend consoles |
