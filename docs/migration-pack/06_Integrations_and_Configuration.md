# 06 — Integrations and Configuration

## 1. External Integrations Inventory

| Integration | Purpose | Current Provider / Endpoint | Implementation File | Auth / Verification | Sandbox / Dev Fallback |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Payment Gateway** | Order creation, Hosted Checkout JS, & async payment webhooks | **Razorpay** (`https://api.razorpay.com/v1/orders`, `https://checkout.razorpay.com/v1/checkout.js`) | `services/payment_service.py`, `templates/payment.html` | HTTP Basic (`RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`); Checkout & Webhook HMAC-SHA256 | Blocks checkout UI with banner if keys missing (`payment.html:L82-L85`) |
| **Transactional Email** | Registration confirmation, receipt, payment reminder (`1h/24h/72h`), contact routing & auto-reply | **Resend** (`https://api.resend.com/emails`) | `services/email_service.py`, `services/reminder_service.py` | `Authorization: Bearer <RESEND_API_KEY>` | `EMAIL_PROVIDER=sandbox` logs preview to `email_logs` with status `sandbox_logged` |
| **Mobile & Track OTP** | 6-digit OTP verification for Junior parent mobile & `/track` access | **No live SMS provider integrated** (`sandbox` mode only) | `services/otp_service.py` | 6-digit code hashed with HMAC-SHA256 (`SECRET_KEY`); `10 min` TTL, `5` attempts max | Returns `sandbox_code` in API response & renders hint in UI (`form.js:L234`) |
| **Bot / CAPTCHA Protection** | Form & order abuse protection on `/register/*`, `/contact`, `/api/payments/create-order` | **Cloudflare Turnstile** (`challenges.cloudflare.com/turnstile/v0/siteverify`) or **hCaptcha** (`api.hcaptcha.com/siteverify`) | `services/captcha_service.py` | Secret key POST verification (`timeout=5s`) | Bypassed cleanly when `CAPTCHA_ENABLED=false` |
| **Web Fonts** | `IBM Plex Sans`, `Source Serif 4`, `IBM Plex Mono` | **Google Fonts** (`fonts.googleapis.com`, `fonts.gstatic.com`) | `templates/base.html:L15-L28` | Public CDN | System sans/serif/mono font stack fallback |
| **Razorpay / Reminder Cron** | Periodic unpaid reminder trigger | External caller (`POST /api/cron/payment-reminders`) | `routes/public.py:L1066-L1084` | `Authorization: Bearer <CRON_SECRET>` or `X-Cron-Secret` | Not auto-scheduled in repo (`vercel.json` absent) |
| **Staff MFA** | Time-based OTP (TOTP) for privileged roles | RFC 6238 Authenticator apps (`pyotp`) | `services/auth_service.py` | Base32 secret (`StaffUser.totp_secret`), `valid_window=1` | Shows raw Base32 + `otpauth://` URI on setup screen (`admin_mfa.html`) |

---

## 2. Environment Variables Catalog (`.env.example` & `config.py`)

> **Security Rule:** All variable values below are masked as `****` or listed as non-secret configuration defaults/formats only. Check live Vercel dashboard for deployed production values (`Unknown` from repo).

| Variable Name | Used In (`config.py` / App) | Purpose | Current Value / Default Behaviour |
| :--- | :--- | :--- | :--- |
| `FLASK_ENV` | `config.py:L18`, `app.py:L59` | Toggles debug mode & cookie defaults | Default `"production"` (dev sets `"development"`) |
| `TESTING` | `config.py:L19` | Disables secure-cookie & dev-secret guard in pytest | Default `false` |
| `SECRET_KEY` | `config.py:L21`, `otp_service.py:L21` | Flask session signing + CSRF + OTP HMAC secret | `****` (falls back to `os.urandom(32).hex()` in prod if unset — **breaks multi-worker sessions!**) |
| `SESSION_COOKIE_SECURE` | `config.py:L30` | Sets `Secure` flag on session cookie | `true` in non-dev, `false` in dev |
| `BASE_URL` | `config.py:L94`, `email_service.py:L46` | Canonical URL for email links & Open Graph logo URL | Default `http://127.0.0.1:5000` |
| `DATABASE_URL` | `config.py:L39`, `alembic/env.py:L17` | PostgreSQL connection URI | `****` (blank locally -> SQLite fallback) |
| `HNNOIX_DB_PATH` | `config.py:L47` | Custom SQLite path override (used by tests/migrations) | Optional path |
| `VERCEL` | `config.py:L50,L99` | Platform flag injected by Vercel runtime | Sets `/tmp/hnnoix.db` and `/tmp/hnnoix_uploads` fallbacks |
| `ORG_NAME` | `config.py:L57` | Brand title across UI & emails | `"HNNOIX Innovation Academy"` |
| `SUPPORT_EMAIL` | `config.py:L58` | Displayed support address | Masked placeholder (`****`) in config/docs |
| `SUPPORT_PHONE` | `config.py:L59` | Displayed support telephone | Masked placeholder (`****`) in config/docs |
| `ORG_ADDRESS` | `config.py:L60` | Footer postal locality | `"Gurugram, Haryana, India"` |
| `BRAND_PRIMARY_HEX` | `config.py:L64` | Base CSS `--color-primary` | `#0B2545` |
| `BRAND_ACCENT_HEX` | `config.py:L65` | Default CSS accent override | `#C26D1F` |
| `GST_RATE_PERCENT` | `config.py:L68` | Tax percentage for fee breakdown | `18` |
| `GST_TREATMENT` | `config.py:L70` | `"inclusive"` or `"exclusive"` pricing mode | `"inclusive"` |
| `COLLEGE_ID_UPLOAD_REQUIRED` | `config.py:L71` | Makes College ID upload mandatory vs optional | `false` |
| `PARENT_OTP_REQUIRED` | `config.py:L74` | Requires Junior parent OTP before submit | `true` |
| `RAZORPAY_KEY_ID` | `config.py:L79` | Razorpay API public key | `****` |
| `RAZORPAY_KEY_SECRET` | `config.py:L80` | Razorpay API secret & checkout HMAC key | `****` |
| `RAZORPAY_WEBHOOK_SECRET` | `config.py:L81` | Razorpay webhook HMAC verification key | `****` |
| `CAPTCHA_ENABLED` | `config.py:L84` | Enables bot verification on public POSTs | `false` |
| `CAPTCHA_PROVIDER` | `config.py:L85` | `"turnstile"` or `"hcaptcha"` | `"turnstile"` |
| `CAPTCHA_SITE_KEY` | `config.py:L86` | Frontend widget public site key | `****` |
| `CAPTCHA_SECRET_KEY` | `config.py:L87` | Server-side CAPTCHA verification secret | `****` |
| `OTP_PROVIDER` | `config.py:L90` | `"sandbox"` (no live SMS gateway implemented yet) | `"sandbox"` |
| `EMAIL_PROVIDER` | `config.py:L91` | `"sandbox"` or `"resend"` | `"sandbox"` |
| `RESEND_API_KEY` | `config.py:L92` | Resend API bearer token | `****` |
| `EMAIL_FROM` | `config.py:L93` | Sender address header | Configured sender identity (`****`) |
| `UPLOAD_FOLDER` | `config.py:L97` | Disk folder for uploaded ID cards | `./uploads` (or `/tmp/hnnoix_uploads`) |
| `REMINDER_HOURS` | `config.py:L105` | Comma-separated unpaid reminder hours | `"1,24,72"` |
| `CRON_SECRET` | `config.py:L110` | Shared secret for `/api/cron/payment-reminders` | `****` (default dev placeholder in code) |
| `RATE_LIMIT_ENABLED` | `config.py:L113` | Enables DB sliding-window rate limiter | `true` |
| `RATE_LIMIT_REGISTRATIONS_PER_HOUR` | `config.py:L114` | Max POSTs `/register/*` per IP/hr | `15` |
| `RATE_LIMIT_PAYMENT_ORDERS_PER_HOUR` | `config.py:L117` | Max POSTs `/api/payments/create-order` per IP/hr | `20` |
| `RATE_LIMIT_LOGINS_PER_15M` | `config.py:L120` | Max POSTs `/admin/login` per IP/15m | `10` |
| `RATE_LIMIT_OTP_PER_HOUR` | `config.py:L123` | Max OTP requests per IP/hr | `10` |
| `BOOTSTRAP_ADMIN_EMAIL` | `config.py:L126` | Initial seeded Super Admin email (only if `staff_users` empty) | `****` |
| `BOOTSTRAP_ADMIN_PASSWORD` | `config.py:L129` | Initial seeded Super Admin password | `****` *(hardcoded fallback default exists in `config.py:L130` — remove before prod!)* |
| `CONTACT_TO_ACADEMY` | `config.py:L134` | Destination desk for Academy Admissions | `****` |
| `CONTACT_TO_CONNECT` | `config.py:L135` | Destination desk for general/partnership enquiries | `****` |
| `CONTACT_TO_HR` | `config.py:L136` | Destination desk for Career & Internship | `****` |
| `CONTACT_RETENTION_DAYS` | `config.py:L137` | Intended retention policy metadata (`config.py` only; no purge cron yet) | `365` |

---

## 3. Static & Media Assets Inventory (`static/` & `static/images/CREDITS.md`)

| Folder | File Count | Total Size (Bytes) | File Types & Notes |
| :--- | :---: | :---: | :--- |
| `static/css/` | `2` | `85,050` | `style.css` (`68,615 B`), `motion.css` (`16,435 B`) |
| `static/js/` | `2` | `45,073` | `form.js` (`29,846 B`), `motion.js` (`15,227 B`) |
| `static/video/` | `2` | `432,869` | `hnnoix-hero.mp4` (`124,922 B`), `hnnoix-hero.webm` (`307,947 B`) — procedural ambient loop generated via FFmpeg (`CREDITS.md:L100-L101`) |
| `static/images/brand/` | `4` | `45,251` | `hnnoix-logo.webp` (`640x156`), `hnnoix-logo.png` (`640x156` for emails/OG), `favicon.png` (`64x64`), `hero-poster.webp` (`1280x720`) |
| `static/images/about/` | `8` | `226,046` | `ceo-portrait.webp`, `ceo-portrait-alt.webp`, `book-cover.webp`, and 5 standards body badges (`badge-3gpp`, `badge-itu`, `badge-tsdsi`, `badge-b6ga`, `badge-tcoe`) derived from `hnnoix.com` |
| `static/images/awards/` | `37` | `2,020,564` | `gallery-01`..`gallery-16` + `media-*` press clippings (`< 107 KB` each) from `hnnoix.com` |
| `static/images/events/` | `26` | `1,463,738` | `900x600` compressed 3:2 WebP event thumbnails derived from `hnnoix.com` |
| `static/images/categories/{college,faculty,junior,professional}/` | `28` (`7` per category) | Local WebP | Each category has `hero.webp` (`1600x600`), `hero-sm.webp` (`800w`), `card.webp` (`800x533`), `card-sm.webp` (`400w`), and `gallery-1..3.webp` (`600x400`). Licensed under `CC BY`, `CC BY-SA`, or Public Domain on Wikimedia Commons (`CREDITS.md:L17-L47`). |
| `static/images/CREDITS.md` | `1` | `10,206` | Complete attribution, licence links, and asset replacement instructions |
