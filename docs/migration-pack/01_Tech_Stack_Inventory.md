# 01 — Tech Stack Inventory

> **Scope & Accuracy:** Read-only audit of `c:\Users\nayan\OneDrive\Desktop\hnnoix`. All versions were verified locally in the project virtual environment (`venv`) and repository manifests. Because the audit environment has no outbound network access, latest PyPI versions and online CVE checks could not be fetched and are marked `Unknown`.

## 1. Current vs Target Stack Summary

| Layer | Current Technology | Verified Version | Target Technology |
| :--- | :--- | :--- | :--- |
| **Backend Language** | Python | `3.13.0` | Python (`3.12+` / `3.13`) |
| **Web Framework** | Flask (`app.py`, `routes/`) | `3.1.3` | Django + Django REST Framework (DRF) |
| **CSRF / Form Security** | Flask-WTF (`CSRFProtect`) | `1.3.0` | Django CSRF middleware / DRF session or JWT auth |
| **ORM** | SQLAlchemy (`models.py`, `db.py`) | `2.1.10` | Django ORM |
| **Schema Migrations** | Alembic (`alembic/`, `alembic.ini`) | `1.20.1` | Django Migrations (`makemigrations` / `migrate`) |
| **Validation** | Pydantic v2 (`schemas/registration.py`) + manual route checks | `2.14.4` | DRF Serializers (or Pydantic + DRF) |
| **HTML Rendering** | Jinja2 Server-Side Templates (`templates/`, 35 files) | Bundled with Flask (`Jinja2`) | React (`Vite` + `TypeScript` + `React Router`) SPA |
| **Frontend Styling** | Hand-authored vanilla CSS (`static/css/style.css`, `motion.css`) | CSS3 (`85,050` bytes total) | Modular CSS / CSS Modules or Tailwind in React |
| **Client Interactivity** | Vanilla ES6+ JS (`static/js/form.js`, `motion.js`) + inline `<script>` blocks | Node runtime present: `v22.14.0` (no Node bundle used) | React + TypeScript components & hooks |
| **Primary Database** | SQLite locally (`hnnoix.db`) / PostgreSQL driver `psycopg[binary]` configured via `DATABASE_URL` | `psycopg 3.3.10` | PostgreSQL (managed Neon / Supabase / RDS) |
| **MFA / Auth** | Flask signed cookie sessions + `werkzeug.security` + `PyOTP` (TOTP) | `pyotp 2.12.4` | Django auth / DRF + `django-otp` (or `pyotp`) |
| **HTTP Client** | `requests` (Razorpay API, Resend API, Turnstile/hCaptcha verify) | `2.34.2` | `requests` or `httpx` |
| **Exports** | Python stdlib `csv` + `openpyxl` (`.xlsx`) | `openpyxl 3.1.5` | Same (`csv` + `openpyxl` via DRF streaming/response) |
| **Testing** | `pytest` + Flask test client + Playwright (Chromium/Firefox/WebKit) + axe | `pytest 8.4.2`, `playwright 1.65.3` | `pytest-django` + DRF `APIClient` + Vitest + Playwright |
| **Hosting** | Vercel Python WSGI entrypoint (`app.py` exporting `app`) | Platform-managed | Separate React static/CDN host + Django/PostgreSQL backend |

---

## 2. Runtime & Language Details

| Component | Details | Source |
| :--- | :--- | :--- |
| **Python Runtime** | Python `3.13.0` (`venv/Scripts/python.exe`) | Verified via CLI |
| **Node.js Runtime** | Node `v22.14.0` installed on host; **not** used in app build (zero JS bundler or `package.json`) | Verified via CLI & repo root |
| **HTML / CSS** | HTML5 Jinja2 templates (`templates/*.html`); CSS3 with CSS custom properties, CSS Grid, Flexbox, `clamp()`, `@media (prefers-reduced-motion: reduce)`, inline SVG Lucide icons (`templates/_icons.html`) | `templates/base.html`, `static/css/style.css`, `static/css/motion.css` |
| **Fonts** | Google Fonts CDN: `IBM Plex Sans`, `Source Serif 4`, `IBM Plex Mono` loaded non-blocking via `media="print" onload="this.media='all'"` + `<noscript>` fallback | `templates/base.html:L15-L28` |
| **Icons** | Inline SVG macros (Lucide-compatible strokes, `1.75px`–`2px`) — zero external icon font or CDN library | `templates/_icons.html`, `templates/_back_btn.html`, `templates/register.html:L5-L23` |
| **Charts** | Pure HTML/CSS horizontal bar tracks (`.bar-chart`, `.bar-fill`) rendered from Python dicts (`services/analytics_service.py`) — zero JS charting library | `templates/admin_overview.html:L28-L80`, `services/analytics_service.py` |
| **Animations & 3D** | Vanilla JS (`IntersectionObserver`, `requestAnimationFrame`, pointer tilt CSS vars, CSS 3D card flip, CSS marquee). **No Three.js, WebGL, GSAP, or canvas globe code exists** (removed in earlier cleanup). | `static/js/motion.js`, `static/css/motion.css` |
| **Video Handling** | `<video id="hero-bg-video">` muted/loop/playsinline with `.hero-video-poster` fallback (`hero-poster.webp`), lazy-populated `data-src` for `.webm` and `.mp4`, guarded by `prefers-reduced-motion`, `navigator.connection.saveData`, 2g/3g check, tab visibility, and `IntersectionObserver` | `templates/index.html:L15-L39`, `static/js/motion.js:L141-L231` |

---

## 3. Python Dependencies Inventory (`requirements.txt` & Installed `venv`)

### 3.1 Declared Runtime & Test Dependencies (`requirements.txt`)

| Package | Specifier (`requirements.txt`) | Installed Version | Purpose | Usage Status | Latest Stable | Known Vulnerabilities |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `Flask` | `>=3.0.0,<4.0.0` | `3.1.3` | Web app factory, routing, sessions, templates | **Used** (`app.py`, `routes/`) | Unknown (offline) | Unknown (`pip-audit` offline) |
| `Flask-WTF` | `>=1.2.1,<2.0.0` | `1.3.0` | Global `CSRFProtect` for HTML forms and JSON fetch headers | **Used** (`app.py:L7,L14,L24`) | Unknown (offline) | Unknown (`pip-audit` offline) |
| `SQLAlchemy` | `>=2.0.0,<3.0.0` | `2.1.10` | ORM models, session management, queries | **Used** (`models.py`, `db.py`, `routes/`, `services/`) | Unknown (offline) | Unknown (`pip-audit` offline) |
| `alembic` | `>=1.13.0,<2.0.0` | `1.20.1` | Database migrations (`0001`–`0004`) | **Used** (`alembic/`) | Unknown (offline) | Unknown (`pip-audit` offline) |
| `psycopg[binary]` | `>=3.2.0,<4.0.0` | `3.3.10` | PostgreSQL v3 driver when `DATABASE_URL` uses Postgres | **Used** (`config.py:L33-L35`) | Unknown (offline) | Unknown (`pip-audit` offline) |
| `pydantic` | `>=2.7.0,<3.0.0` | `2.14.4` | Registration payload validation & field normalisation | **Used** (`schemas/registration.py`) | Unknown (offline) | Unknown (`pip-audit` offline) |
| `pyotp` | `>=2.9.0,<3.0.0` | `2.12.4` | TOTP secret generation & verification for staff MFA | **Used** (`services/auth_service.py`) | Unknown (offline) | Unknown (`pip-audit` offline) |
| `requests` | `>=2.32.0,<3.0.0` | `2.34.2` | Outbound HTTP to Razorpay, Resend, Turnstile/hCaptcha | **Used** (`payment_service.py`, `email_service.py`, `captcha_service.py`) | Unknown (offline) | Unknown (`pip-audit` offline) |
| `openpyxl` | `>=3.1.2,<4.0.0` | `3.1.5` | Excel `.xlsx` generation for admin/finance/roster exports | **Used** (`services/export_service.py`) | Unknown (offline) | Unknown (`pip-audit` offline) |
| `pytest` | `>=8.0.0,<9.0.0` | `8.4.2` | Automated test runner (included in `requirements.txt` rather than separate `requirements-dev.txt`) | **Used** (`tests/`) | Unknown (offline) | Unknown (`pip-audit` offline) |

> **Flagged:** `pytest` is listed directly in production `requirements.txt` (`requirements.txt:L10`), increasing production install size unless split into `requirements-dev.txt`.

### 3.2 Additional Packages Found in Local `venv` (Not in `requirements.txt`)

| Package | Installed Version | Purpose | Repo Reference | Flag |
| :--- | :--- | :--- | :--- | :--- |
| `playwright` | `1.65.3` | Headless browser QA & layout tests | Imported by `tests/test_qa_13_ui_accessibility.py` & `test_widescreen_and_mobile_layout.py` | **Missing from `requirements.txt`** (fails if CI installs only `requirements.txt`) |
| `axe-playwright-python` | `0.1.10` | WCAG accessibility checks in QA tests | Imported by `tests/test_qa_13_ui_accessibility.py` | **Missing from `requirements.txt`** |
| `pillow` | `13.0.0` | Image processing (likely used during asset optimization) | Not imported by runtime app or tests | Dev utility only |
| `pytest-cov` / `coverage` | `7.1.0` / `7.18.0` | Test coverage measurement (`.coverage` file present) | Not in runtime code | Dev utility only |
| `locust` | `2.48.0` | Load testing tool | Not referenced in runtime or tests | Unused in repo |
| `pip_audit` | `2.10.1` | Dependency vulnerability scanner | Not referenced in repo | Security audit CLI |
| `flask-cors` | `6.0.5` | Flask CORS extension | **0 matches** across `.py` files | **Unused in repo** |
| `Flask-Login` | `0.6.3` | Flask user session extension | **0 matches** across `.py` files (custom `flask_session` auth used instead) | **Unused in repo** |

**Audit Note (`pip-audit`):** Running `.\venv\Scripts\pip-audit.exe --local` attempted to query `https://pypi.org/pypi/.../json` and failed with `NameResolutionError: Failed to resolve 'pypi.org'` because this audit environment is offline. Run `pip-audit -r requirements.txt` in an online CI environment prior to migration cutover.

---

## 4. Build, Dev Tooling & Repo Configuration Check

| File / Folder | Status in Repo | Purpose / Finding |
| :--- | :--- | :--- |
| `pytest.ini` | **Present** | Sets `pythonpath = .` and `testpaths = tests` (`3` lines). |
| `.env.example` | **Present** | Documents `33` environment variable keys (`63` lines). |
| `alembic.ini` | **Present** | Default `sqlalchemy.url = sqlite:///hnnoix.db`; overridden dynamically in `alembic/env.py:L17` via `Config.get_database_url()`. |
| `requirements.txt` | **Present** | Single `10`-line dependency file (`Flask` through `pytest`). |
| `vercel.json` | **Absent** | Relies on Vercel automatic Python runtime discovery of root `app.py` exporting `app`. |
| `package.json` / `lock` files | **Absent** | No Node/npm build pipeline exists (`npm audit` not applicable). |
| `pyproject.toml` / linters (`ruff`, `black`, `flake8`, `mypy`) | **Absent** | No formatter, linter, or type-checker configuration in repo. |
| `Dockerfile` / `docker-compose.yml` / `Makefile` / `.github/` CI | **Absent** | No container definitions or GitHub Actions CI workflows exist. |

---

## 5. Hosting & Deployment Profile (Current)

- **Current Target:** Vercel Python Serverless Function (`app.py` exports `app = create_app()` at `app.py:L56`).
- **Observed Live Domain Reference:** `https://hnnoix-registration.vercel.app` (`README.md:L94`).
- **Vercel-Specific Coupling in Code:**
  1. `config.py:L36-L38`: When `os.environ.get("VERCEL")` is set and `DATABASE_URL` / `HNNOIX_DB_PATH` are empty, `Config.get_database_url()` falls back to `sqlite:////tmp/hnnoix.db` (ephemeral across cold starts; flagged by `test_qa_15_2_vercel_must_require_postgres_not_sqlite_tmp`).
  2. `config.py:L67-L71`: `UPLOAD_FOLDER` switches to `/tmp/hnnoix_uploads` when `VERCEL` env var is truthy (ephemeral local disk — uploaded College IDs disappear after serverless recycle).
  3. `app.py:L45-L49`: `@application.before_request` runs `ensure_db()` on every request in case `/tmp/hnnoix.db` was wiped on a serverless cold start.
  4. `services/audit_service.py:L19-L27` and `services/rate_limit.py:L14-L18`: Parse `X-Forwarded-For` header (first IP) assuming Vercel reverse proxy.
  5. `services/reminder_service.py:L3` & `routes/public.py:L1066-L1084`: `POST /api/cron/payment-reminders` expects an external cron caller (e.g., Vercel Cron or GitHub/external scheduler) sending `CRON_SECRET`. **No `vercel.json` cron schedule is committed.**
- **Unverified Vercel Settings:** Actual Vercel Project Environment Variables, custom domains, build/output settings, and live Vercel Cron definitions live in the Vercel dashboard (cannot be read from the repository).
