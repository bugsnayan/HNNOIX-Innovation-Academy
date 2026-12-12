# 08 — Security, Testing and Quality

## 1. Security Posture Audit

| Security Control | Current Implementation | Verified Evidence / Gaps |
| :--- | :--- | :--- |
| **Staff Authentication** | Password hash (`werkzeug.security.generate_password_hash` / `check_password_hash`), rate-limited `/admin/login` (`10 / 15m`), clears & rotates session on login (`routes/admin.py:L189`). | **Gap (`test_qa_6_4`):** TOTP codes are NOT tracked against single-use replay inside the same 30s time window (`verify_totp_code` only calls `pyotp.TOTP.verify(..., valid_window=1)`). |
| **MFA (TOTP)** | Mandatory (`PRIVILEGED_MFA_ROLES`) for `Super Admin`, `Academy Admin`, `Finance User` (`auth_service.py:L28-L32`). | Enforced in `_require_authenticated_staff` and `@require_permission`. `Admissions Coordinator` & `Management Viewer` do not have mandatory MFA by default unless `mfa_enabled=True`. |
| **RBAC Matrix** | 5 roles with 15 deny-by-default permissions (`auth_service.py:L35-L51`). Minor PII redacted for `Finance User`; Razorpay internals stripped for `Admissions Coordinator` (`L142-L166`). | Enforced on HTML & `/admin/api/*` endpoints. Public `/track` OTP session (`tracked_registration_id`) cannot satisfy `staff_user_id` checks. |
| **Session Cookies** | `SESSION_COOKIE_HTTPONLY = True`, `SESSION_COOKIE_SAMESITE = "Lax"`, `SESSION_COOKIE_SECURE = true` (non-dev), `WTF_CSRF_TIME_LIMIT = 3600` (`config.py:L28-L34`). | **Risk:** If `SECRET_KEY` is omitted outside dev/test, `config.py:L24` generates `os.urandom(32).hex()` per process, invalidating cookies across serverless instances! |
| **CSRF Protection** | Global `CSRFProtect` (`app.py:L14,L24`) validates HTML form tokens and `X-CSRFToken` JSON headers. Exempts only `/api/webhooks/razorpay` and `/api/cron/payment-reminders` (`app.py:L31-L32`). | Working across public forms, AJAX calls, and admin mutations. |
| **Security HTTP Headers & CORS** | **No `@app.after_request` security headers middleware.** Zero matches across codebase for `X-Frame-Options`, `X-Content-Type-Options`, `Content-Security-Policy`, or `flask_cors`. | **Defect (`test_qa_9_4`):** `X-Content-Type-Options: nosniff`, `X-Frame-Options`, and `CSP` are missing on responses! (`flask-cors 6.0.5` is installed in `venv` but unused.) |
| **Rate Limiting** | DB-backed sliding window (`rate_limit_hits` table, `services/rate_limit.py`) across registrations (`15/hr`), payment orders (`20/hr`), OTP (`10/hr`), admin logins (`10/15m`), contact (`5/hr`). | Uses first `X-Forwarded-For` IP (`trust proxy` assumption). No separate rate limit on `/api/otp/verify` or `/admin/mfa` brute-force guesses beyond OTP's 5-attempt limit per challenge. |
| **File Uploads** | Validates allowed extension (`.pdf`, `.jpg`, `.jpeg`, `.png`), size `<= 5 MB`, `secure_filename()`, and binary magic bytes (`%PDF`, JPEG SOI, PNG header) (`services/storage_service.py:L21-L69`). | Files save with `PENDING_` prefix before `generate_registration_id()` runs (`routes/public.py:L519-L520`). Stored on local FS / `/tmp` (ephemeral on Vercel). |
| **Audit Logging & PII Hygiene** | `AuditLog` records logins, failed logins, MFA setup/fail, status changes, minor profile views (`minor_record_view`), doc downloads, waivers, refunds, exports, role/programme edits. Export cells neutralize CSV/XLSX formula injection (`=,+,-,@,\t,\r`) (`export_service.py:L13-L22`). Emails omit student PII (`email_service.py:L3-L5`). **No `print()`/`logger` leaks** in `routes/`. | **Gap (`test_qa_4_1`):** Failed webhook signature attempts are NOT written to `AuditLog`. **Gap (`test_qa_9_4` / Django migration):** Add `HSTS`, `CSP`, `X-Frame-Options`, `nosniff` headers. |
| **Bootstrap Credential Fallback** | `config.py:L129-L131` ships a hardcoded default `BOOTSTRAP_ADMIN_PASSWORD` (`****`) when `staff_users` is empty. | **Critical pre-prod action:** Require explicit env var / CLI management command instead of code fallback. |

---

## 2. Automated Test Suite Results & Coverage

### 2.1 Current Full Test Run (Observed Read-Only Run: `pytest -q`)

- **Command Run:** `.\venv\Scripts\pytest.exe -q`
- **Scope:** All `25` test modules (`tests/test_*.py`, excluding nothing).
- **Result:** **`205 passed, 24 failed`** in **`307.15s`** (`5m 07s`).
- **Functional vs QA Red-Team Breakdown:**
  - All core functional/UI suites (`test_auth_rbac_audit`, `test_category_themes`, `test_company_pages_and_contact`, `test_motion_and_branding`, `test_payments_webhook`, `test_phase2`, `test_phase3`, `test_status_and_fees`, `test_validation`, `test_widescreen_and_mobile_layout`, plus `test_qa_02`, `05`, `07`, `12`, `14`) **passed** with zero failures.
  - All **`24` failures** reside exclusively inside the **`tests/test_qa_*.py` security/audit defect suite**, exposing **real open defects** in the current codebase:

| Test Module | Failing Test(s) & Root Cause |
| :--- | :--- |
| `test_qa_01_validation.py` (`2`) | `double..dots@example.com` and `>180/254`-char emails return `302` (accepted!) instead of `400` (`EMAIL_REGEX` too permissive, no max length check). |
| `test_qa_03_fees.py` (`1`) | Deactivating a `Programme` row causes `routes/public.py:L552` `abort(500)` instead of clean `400`/`404` user error. |
| `test_qa_04_payments.py` (`3`) | (1) Tampered webhook returns `401` without inserting `AuditLog`; (2) Webhook ignores `amount`/`currency` mismatch (`200` instead of `400`); (3) Concurrent webhook/verify race produced `2` `payment_confirmed` audit entries (`mark_order_paid_from_verification` reads `Registration` without `SELECT ... FOR UPDATE` row lock). |
| `test_qa_06_auth_rbac.py` (`1`) | TOTP replay within same 30s window accepted (`302` instead of `401`). |
| `test_qa_08_rate_limit_abuse.py` (`1`) | Duplicate banner in `admin_detail.html` matches `email` OR `mobile` (`routes/admin.py:L703`), missing `(full_name + dob)` match expected by test. |
| `test_qa_09_security.py` (`1`) | Missing `X-Content-Type-Options: nosniff`, `X-Frame-Options`, `CSP` HTTP headers. |
| `test_qa_10_db_migrations.py` (`1`) | `alembic check` reports schema drift (`batch_id` FK/index & `receipt_number` unique constraint missing in migration scripts `0002`/`0003` vs `models.py`). |
| `test_qa_11_notifications.py` (`1`) | `reminder_service.py:L39-L49` skips milestone if *any* `EmailLog` exists (even `status == 'failed'`), so failed reminders are never retried. |
| `test_qa_13_ui_accessibility.py` (`11`) | `3` headless Firefox launch errors (`firefox-1572` env issue), `6` Chromium/WebKit offline Google Fonts `ERR_NAME_NOT_RESOLVED` console errors, `1` Axe contrast scan caught mid-500ms `.reveal-up` fade, `2` back-button alignment/size mismatches (`heroLeftDiff 51px`, circle `40px` vs `36px`). |
| `test_qa_15_deploy.py` (`2`) | Missing `/health` endpoint (`404`); Vercel `Config.get_database_url()` falls back to `sqlite:////tmp/hnnoix.db` when `DATABASE_URL` unset. |

### 2.2 Stale `.coverage` Artifact Observation
- A `.coverage` file exists at repo root dated **`2026-12-09 23:28:03`** (pre-Phase 4 `/about-us`, `/about-ceo`, `/awards`, `/contact`). Running `coverage report` against that stale file showed **`71%` overall** (`2,795` statements, `808` missed; lowest coverage in `email_service.py` `38%`, `routes/public.py` `52%`, `routes/admin.py` `53%`, `captcha_service.py` `56%`). Current post-Phase 4 line coverage is **Unknown** until re-run with `--cov`.

---

## 3. Code Quality & Technical Debt Observations

1. **Duplicate Validation Logic:** Client-side rules in `static/js/form.js` duplicate `schemas/registration.py` rules (e.g., mobile, email, GSTIN, consumer domains), increasing drift risk unless React validates from shared schema metadata / API contracts.
2. **In-Memory Python Filtering for Admin & Overview (`routes/admin.py:L481-L492`, `analytics_service.py:L21-L51`):** `state` filtering and analytics pull all matching `Registration` rows into Python and parse `form_data` JSON per row (`O(N)` memory/CPU growth).
3. **Lack of Linters / Type Checkers:** No `ruff`, `flake8`, `black`, `mypy`, or `eslint`/`tsc` configs exist in the repo.
4. **Silent Exception Swallowing:** Several `except Exception:` blocks (`analytics_service.py:L46`, `email_service.py:L33,L128`, `payment_service.py:L54`) return empty defaults or `"failed"` without structured server error logging, hindering production incident debugging.
