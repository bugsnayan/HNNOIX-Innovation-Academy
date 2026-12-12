# 11 — Glossary and Commands

## 1. Glossary

| Term | Plain-English Meaning in This Codebase |
| :--- | :--- |
| **HDBI Module 2** | HNNOIX Digital Business Infrastructure Module 2 — the Inventor Registration & Staff Admin Portal audited here. |
| **Category Slug** | One of the 4 applicant tracks: `junior` (Classes 6–12), `college` (UG/PG), `faculty` (Faculty/Researcher), `professional` (Industry). |
| **Registration ID** | Unique human-readable applicant key (`HNX-JR-0001`, `HNX-CS-0001`, `HNX-FR-0001`, `HNX-IP-0001`) incremented atomically in `registration_sequences`. |
| **Price Locking / Fee Snapshot** | Saving `fee`, `base_fee`, `discount_amount`, `gst_rate`, and `gst_amount` onto `registrations` at submission time so later admin fee edits (`Programme` v2+) never alter past applicants' dues. |
| **GST Inclusive Pricing** | Default (`GST_TREATMENT=inclusive`): published fee (`₹9,000`–`₹30,000`) is the final total payable; the 18% GST component is back-calculated for receipt breakdown. |
| **Webhook Idempotency** | Storing Razorpay's `event_id` (or payload SHA-256) in `webhook_events` so duplicate webhook deliveries return `200 already_processed` without double-recording payment. |
| **Waiver / Scholarship** | Documented fee exception recorded by `Finance User` or `Super Admin` (`waivers` table) allowing enrolment status to move to `Confirmed` without `payment_status == 'Paid'`. |
| **TOTP MFA** | Time-based One-Time Password (`pyotp`) required via authenticator app for `Super Admin`, `Academy Admin`, and `Finance User`. |
| **RBAC Redaction (`sanitize_registration_for_role`)** | Field-level masking in `services/auth_service.py`: hides Junior minor PII from `Finance User` and hides Razorpay order internals from `Admissions Coordinator`. |
| **Formula Injection Guard (`_safe_cell`)** | Prefixing CSV/XLSX cells starting with `=`, `+`, `-`, `@`, `\t`, `\r` with `'` so spreadsheets cannot execute formulas on admin export. |
| **Alembic Drift** | Mismatch detected by `alembic check` between `models.py` declarations (`batch_id` FK/index, `receipt_number` unique constraint) and `alembic/versions/` scripts, or `hnnoix.db` `alembic_version` lagging behind `0004`. |
| **TBC (`To be confirmed`)** | Placeholder flag in `content/about_ceo.json` and `content/awards.json` that keeps unverified details hidden until confirmed. |

---

## 2. Exact Commands for the Current Project (Windows PowerShell)

> **Audit Reminder:** Only run migration/start commands in an isolated development or test environment — never against production credentials.

### Initial Local Setup

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

### Run Database Migrations (Fresh / Dev Database)

```powershell
# Upgrade current DATABASE_URL / hnnoix.db schema to latest revision (0004_contact_messages)
.\venv\Scripts\alembic upgrade head

# Check current revision and detect schema drift
.\venv\Scripts\alembic current
.\venv\Scripts\alembic check
```

### Start Local Development Server

```powershell
$env:FLASK_ENV="development"
$env:SESSION_COOKIE_SECURE="false"
.\venv\Scripts\python.exe app.py
# Public Home:    http://127.0.0.1:5000/
# Track Portal:   http://127.0.0.1:5000/track
# Staff Portal:   http://127.0.0.1:5000/admin/login
```

### Run Automated Tests & Coverage

```powershell
# Run full test suite (API, DB, Security QA, Playwright UI)
.\venv\Scripts\pytest.exe -v

# Quiet summary run (observed: 205 passed, 24 failed in 307.15s)
.\venv\Scripts\pytest.exe -q

# Optional: inspect existing coverage report or re-run with pytest-cov (when installed)
.\venv\Scripts\coverage.exe report
.\venv\Scripts\pytest.exe --cov=. --cov-report=term-missing
```

### Security & Dependency Checks (Requires Online Access to PyPI)

```powershell
.\venv\Scripts\pip-audit.exe -r requirements.txt
```

### Frontend Build Note

No `package.json`, `npm`, `vite`, or CSS/JS build step exists in the current repository. Static assets under `static/` are served directly by Flask (`/static/<path:filename>`).
