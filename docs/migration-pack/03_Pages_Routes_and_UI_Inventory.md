# 03 — Pages, Routes and UI Inventory

> Every URL verified directly from `app.url_map` (`55` total routes including `/static/<path:filename>`), `routes/public.py`, and `routes/admin.py`.

## 1. Public & Registrant Pages

| Route(s) & Methods | Handler (`routes/public.py`) | Template | Auth Required | Data Loaded | Forms / Interactive Actions | Motion / Video |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `GET /` | `index` (`L111`) | `index.html` | Public | Active `Programme` rows, `category_themes.json`, fee range, GST settings | Category links, Track CTA, FAQ `<details>` | `motion.css`, `motion.js`, hero looping video (`#hero-bg-video`), scroll progress bar, staggered card `reveal-up` |
| `GET, POST /register/<category>` (`junior`, `college`, `faculty`, `professional`) | `register` (`L415`) | `register.html` | Public | `Programme`, `category_themes.json`, optional `RegistrationDraft` (`?draft=`), GST/OTP/CAPTCHA config | 3-step form (`form.js`): Details, Interests/Preferences, Review, Parent OTP (Junior), ID Upload (College), Sponsor GSTIN (Pro), Coupon, Save Draft | None (`motion.js` excluded); subtle CSS step-panel transition (`150–250ms`) |
| `GET /payment/<registration_id>` | `payment` (`L740`) | `payment.html` | Public (by Reg ID) | `Registration`, latest `PaymentOrder`, `category_themes.json`, Razorpay key ID | Calls `/api/payments/create-order`, opens Razorpay Checkout JS modal, verifies via `/api/payments/verify` | None |
| `GET /confirmation/<registration_id>` | `confirmation` (`L883`) | `confirmation.html` | Public (by Reg ID) | `Registration`, `category_themes.json` | Navigation links to `/track`, `/payment/<id>`, `/` | None |
| `GET /track` | `track_registration_page` (`L929`) | `track.html` | Public ID + OTP session | `Registration` (only if `flask_session["tracked_registration_id"] == reg_id`), theme | Two-step JS/API OTP flow (`/api/track/send-otp`, `/api/track/verify`), links to receipt & retry payment | None (`_back_btn` circle) |
| `GET /track/receipt/<registration_id>` | `download_receipt` (`L1025`) | `receipt.html` | Requires `/track` OTP session + `Paid` | `Registration` fee breakdown & `receipt_number` | Browser print / save-as-PDF receipt view | None |
| `GET /about` | `about_redirect` (`L213`) | — | Public | — | HTTP `301` redirect to `/about-us` | — |
| `GET /about-us` | `about_us` (`L218`) | `about.html` | Public | `content/about.json`, top 3 events from `content/about_ceo.json` | CTAs to `/#programmes` and `/contact` | `motion.css`, `motion.js`, counters, scroll progress bar, `reveal-*`, 3D tilt |
| `GET /about-ceo` | `about_ceo` (`L226`) | `about_ceo.html` | Public | `content/about_ceo.json` (stats, timeline, credentials, 69+ events, media, moments) | Rotating role text, 3D stat flip cards, inline JS event category filter chips & "Show more" pagination, lightbox | `motion.css`, `motion.js`, parallax portrait, timeline rail fill, marquee strip, lightbox |
| `GET /awards` | `awards` (`L232`) | `awards.html` | Public | `content/awards.json`, count of `about_ceo.json` events | Opposite-direction dual image marquees, press filter chips (`awards.html` inline script), lightbox | `motion.css`, `motion.js`, counters, dual marquees, lightbox, tilt |
| `GET, POST /contact` | `contact` (`L247`) | `contact.html` | Public | `content/contact.json` | Contact form (`website` honeypot, optional Turnstile/hCaptcha, inquiry routing, auto-reply email) | None |
| `GET /privacy` | `privacy_policy` (`L198`) | `policy_privacy.html` | Public | Brand globals (`org_name`, `support_email`, etc.) | Static legal page with circled back arrow | None |
| `GET /terms` | `terms_page` (`L203`) | `policy_terms.html` | Public | Brand globals | Static legal page with circled back arrow | None |
| `GET /refund-policy` | `refund_policy_page` (`L208`) | `policy_refund.html` | Public | Brand globals | Static legal page with circled back arrow | None |

---

## 2. Admin & Staff Portal Pages (`routes/admin.py`)

> Every `/admin*` view (except `/admin/login`, `/admin/mfa`, `/admin/mfa/setup`) checks authenticated staff session (`admin_unauthorized.html` `401` on `/admin` or redirect to login, plus `@require_permission` returning `admin_forbidden.html` `403` for role denials).

| Route(s) & Methods | Handler (`routes/admin.py`) | Template | Role Access | Capabilities / UI |
| :--- | :--- | :--- | :--- | :--- |
| `GET, POST /admin/login` | `login` (`L151`) | `admin_login.html` | Public -> Staff | Email/password login, rate-limited (10 / 15m), clears & rotates session, routes privileged roles to TOTP MFA |
| `GET, POST /admin/mfa/setup` | `mfa_setup` (`L241`) | `admin_mfa.html` (`mode="setup"`) | Pending MFA staff | Displays Base32 TOTP secret & `otpauth://` URI for enrollment, verifies first code |
| `GET, POST /admin/mfa` | `mfa_verify` (`L314`) | `admin_mfa.html` (`mode="verify"`) | Pending MFA staff | 6-digit TOTP code verification |
| `POST /admin/logout` | `logout` (`L380`) | — | Authenticated | Records `logout` audit entry, clears session, redirects to `/admin/login` |
| `GET /admin/overview` | `overview` (`L407`) | `admin_overview.html` | Super Admin, Academy Admin, Management Viewer | Date-range filter, 6 KPI cards, 5 CSS bar charts (`by_category`, `payment_status`, `over_time`, `by_state`, `lead_source`) |
| `GET /admin` | `dashboard` (`L511`) | `admin.html` | Super Admin, Academy Admin, Admissions Coordinator (redirects Viewer -> Overview, Finance -> Finance) | Paginated table (`15/page`), multi-filters (`category`, `programme`, `batch_id`, `state`, `payment_status`, `enrolment_status`, `date_from`, `date_to`, `q`), sorting, inline status dropdowns, bulk actions (`confirm`, `assign_batch`, `send_email`, `export_csv`/`xlsx`) |
| `GET /admin/registrations/<registration_id>` | `registration_detail` (`L660`) | `admin_detail.html` | Super Admin, Academy Admin, Admissions Coordinator | Full profile, possible duplicate banner (matching email/mobile), uploaded docs, status form with mandatory reason, internal notes form, audit timeline, gateway summary (hidden from Coordinator) |
| `GET /admin/finance` | `finance_dashboard` (`L900`) | `admin_finance.html` | Super Admin, Finance User | Finance KPIs (Gross, Outstanding, Refunded, Net), orders & reconciliation toggle, waiver/scholarship approval form, full/partial refund initiation & approve/reject controls, Finance CSV/XLSX export. **Junior minor PII masked.** |
| `GET, POST /admin/batches` | `manage_batches` (`L1170`) | `admin_batches.html` | Super Admin, Academy Admin | Create cohorts (capacity, mode, dates, auto-promote flag), occupancy meters, manual waitlist promotion button, batch roster CSV/XLSX export |
| `GET, POST /admin/programmes` | `manage_programmes` (`L1284`) | `admin_programmes.html` | Super Admin, Academy Admin | Versioned programme fees (`v1`, `v2`... preserving old registrations), GST config per row, fee history table, coupon creator, versioned refund policy editor |
| `GET, POST /admin/communications` | `communications` (`L1438`) | `admin_communications.html` | Super Admin, Academy Admin | Editable `EmailTemplate` subject/intro rows + latest `100` `EmailLog` records |
| `GET /admin/messages` | `messages_inbox` (`L1856`) | `admin_messages.html` | Super Admin, Academy Admin, Admissions Coordinator | Filterable `ContactMessage` triage inbox (status counts: `New`, `In progress`, `Closed`), interest/search filters, inline status & `admin_notes` update |
| `GET /admin/audit-logs` | `audit_logs` (`L1561`) | `admin_audit_logs.html` | Super Admin only | Filterable (`action`, `actor`, `record_id`, `date_from`, `date_to`) immutable audit trail (latest `250` rows) |
| `GET, POST /admin/staff` | `manage_staff` (`L1604`) | `admin_staff.html` | Super Admin only | Create staff users, view MFA status, update staff RBAC roles |

*(Mutation endpoints `/admin/update-status/*`, `/admin/registrations/bulk`, `/admin/registrations/*/notes`, `/admin/documents/*`, `/admin/finance/*`, `/admin/batches/*/promote`, `/admin/batches/*/roster`, `/admin/export`, `/admin/messages/*/status`, plus `/admin/api/*` and `/api/*` are detailed in Document 04.)*

---

## 3. Shared UI Components Inventory

| Component | Current Implementation File(s) | Behaviour & Props |
| :--- | :--- | :--- |
| **Header & Navigation** | `templates/base.html:L49-L152` | Sticky navy header (`#0B2545`), orange accent bottom line, brand tile + title, 7 equal-height nav items (`Home`, `About Us`, `About CEO`, `Awards`, `Programmes`, `Contact Us`, outlined `Staff Portal`), active state (`aria-current="page"`), mobile hamburger drawer (`<960px`, Escape & outside-click close). |
| **Brand Logo & Favicon** | `templates/base.html:L12,L52-L60,L158-L167` | Local `hnnoix-logo.webp` (`640x156`) inside white rounded badge (`.brand-logo-badge`), `favicon.png` (`64x64`), `hnnoix-logo.png` for email/OG. |
| **Footer** | `templates/base.html:L155-L183` | Brand tile, address (`Sector 18, Gurugram, Haryana 122015` via `Config.ORG_ADDRESS`), 8 nav links (`About Us`, `About CEO`, `Awards & Achievements`, `Contact Us`, `Privacy Policy`, `Terms`, `Refund Policy`, `Track Application`). |
| **Circled Back Arrow & Category Back Pill** | `templates/_back_btn.html`, `templates/_category_back_btn.html` | Single Jinja macro `back_button(variant='pill'|'circle', accent='category'|'navy', history_back=bool)`. `circle` uses `js-history-back` (same-origin history.back or fallback `/`); `pill` displays `"Not your category? Switch"` with JS dirty-form dialog (`#leave-confirm-dialog`). |
| **Category Cards (Home)** | `templates/index.html:L86-L145` | 4-column CSS subgrid/equal-height cards with category image (`srcset`), programme pill, category label, 2-line description, divider, 3 aligned rows (Eligibility, Duration, Base Fee), and accent CTA button. |
| **Track & Fee Comparison Table** | `templates/index.html` + `routes/public.py:L146-L182` | `table-layout: fixed` 6-column comparison synced directly from active `Programme` rows, horizontal scroll container on mobile (`<900px`). |
| **FAQ Accordion** | `templates/index.html` | Native HTML `<details>` / `<summary>` disclosures for eligibility, fees, refunds, schedule, certificates. |
| **Registration Step Indicator & Sticky Summary Rail** | `templates/register.html` + `static/js/form.js` | 3 clickable/status-aware step pills (`1. Details`, `2. Interests & Preferences`, `3. Review`), paired with sticky `.summary-rail` showing dynamic base fee, coupon discount, GST breakdown, and `/track` link. |
| **Status Badges** | `.status-pill.status-*` across templates + `style.css` | CSS semantic pills for payment (`paid`, `payment-pending`, `payment-failed`, `refunded`, etc.) and enrolment (`submitted`, `under-verification`, `confirmed`, `waitlisted`, `cancelled`). |
| **Marquee Image Strips** | `templates/_marquee.html`, `static/css/motion.css`, `static/js/motion.js:L330-L377` | Dual-track infinite CSS horizontal strip (`reverse` prop supported), pauses on hover/focus/touch, clickable primary slides trigger shared lightbox (no visible pause button). |
| **Accessible Lightbox Modal** | `templates/_lightbox.html`, `static/js/motion.js:L261-L328` | Dialog with `role="dialog"`, `aria-modal="true"`, image counter (`1 / N`), Prev/Next buttons, Escape & arrow-key support, restores focus on close. |
| **Animated Counters & 3D Flip Tiles** | `templates/about.html`, `about_ceo.html`, `awards.html`, `motion.js` | `[data-count-to]` ease-out cubic 1.5s counter on scroll; `[data-stat-flip]` `<button aria-pressed>` front/back CSS 3D flip cards. |
| **Career Timeline** | `templates/about_ceo.html:L125-L146`, `motion.js:L424-L439` | `<ol class="career-timeline">` with scroll-driven `--rail-progress` fill and alternating `reveal-left`/`reveal-right` milestones (hidden entries skipped). |
| **Filter Chips & Pagination** | `templates/about_ceo.html:L278-L345`, `templates/awards.html` | Category pill buttons (`aria-pressed`), live visible count label, `"Show more"` progressive reveal (`9` initial items). |
| **Contact Form & Triage Inbox** | `templates/contact.html`, `templates/admin_messages.html` | Public enquiry form with hidden `website` honeypot, consent check, desk routing (`Academy`, `HR`, `Connect`), and staff triage queue. |
| **Admin App Shell** | `templates/_admin_shell.html` | Role-filtered left sidebar (`Operations`, `Governance`), topbar breadcrumb + quick search + user badge. |

---

## 4. Redirects & Error Pages

| Trigger | Current Behaviour | File Reference |
| :--- | :--- | :--- |
| `/about` | `301` Permanent Redirect -> `/about-us` | `routes/public.py:L212-L214` |
| `/register/<invalid>` or unknown `registration_id` | `abort(404)` -> Flask default HTML 404 (no custom `404.html` or `500.html` template exists) | `routes/public.py:L418,L750,L893` |
| Unauthenticated `/admin` | Renders `templates/admin_unauthorized.html` with HTTP `401` | `routes/admin.py:L515` |
| Unauthenticated other `/admin/*` GET routes | `auth_service.require_permission` checks session; redirects or renders `admin_unauthorized.html` (`401` on `/admin/api/*` JSON error) | `services/auth_service.py:L88-L115` |
| Missing role permission on `/admin/*` | Renders `templates/admin_forbidden.html` (`403`) or JSON `403` on `/admin/api/*` | `services/auth_service.py` |
| `/admin` role landing redirect | `Management Viewer` -> `/admin/overview`; `Finance User` -> `/admin/finance` | `routes/admin.py:L517-L520` |

---

## 5. Suggested React (`Vite + TypeScript + React Router`) Component Tree

```text
src/
├── app/
│   ├── router.tsx                  # BrowserRouter / createBrowserRouter (/ , /register/:category, /about-us, etc.)
│   └── AuthProvider.tsx            # Staff auth + role/MFA context for /admin/* ProtectedRoute
├── layouts/
│   ├── PublicLayout.tsx            # Sticky SiteHeader, MobileDrawer, ScrollProgressBar, SiteFooter, <Outlet />
│   └── AdminLayout.tsx             # Sidebar + TopUtilityBar + Breadcrumb + QuickSearch + <Outlet />
├── components/
│   ├── ui/
│   │   ├── BackButton.tsx          # Replaces _back_btn.html (variant="pill" | "circle", accent, dirtyGuard)
│   │   ├── StatusPill.tsx          # Payment & Enrolment status badges
│   │   ├── LightboxModal.tsx       # Accessible Escape/Arrow dialog replacing _lightbox.html
│   │   ├── MarqueeStrip.tsx        # Infinite CSS strip + touch pause + lightbox trigger
│   │   ├── AnimatedCounter.tsx     # IntersectionObserver cubic ease-out number counter
│   │   └── UnsavedChangesDialog.tsx# Replaces #leave-confirm-dialog
│   └── registration/
│       ├── CategoryCard.tsx        # Equal-height home card driven by categoryThemes config
│       ├── ComparisonTable.tsx     # 6-col responsive comparison table synced from /api/programmes
│       ├── StepIndicator.tsx       # 3-step indicator with theme accent
│       ├── StickyFeeSummary.tsx    # Live Base Fee + Coupon + GST + Track link rail
│       ├── JuniorFields.tsx / CollegeFields.tsx / FacultyFields.tsx / ProfessionalFields.tsx
│       ├── ParentOtpWidget.tsx     # Send & verify 6-digit OTP
│       └── RazorpayCheckoutButton.tsx
└── pages/
    ├── public/   (HomePage, RegisterPage, PaymentPage, ConfirmationPage, TrackPage, ReceiptPage, ContactPage)
    ├── info/     (AboutUsPage, AboutCeoPage, AwardsPage, PolicyPage)
    └── admin/    (LoginPage, MfaPage, OverviewPage, RegistrationsPage, RegistrationDetailPage,
                   FinancePage, BatchesPage, ProgrammesPage, CommunicationsPage, MessagesPage, StaffPage, AuditLogsPage)
```
