# 07 — Frontend Design System and Motion

## 1. Visual Tokens & Category Theme System

### 1.1 Base Design Tokens (`static/css/style.css:L6-L57`)

| Category | CSS Variables | Default Value |
| :--- | :--- | :--- |
| **Brand** | `--color-primary`, `--color-primary-hover`, `--color-accent`, `--color-accent-hover`, `--color-accent-soft`, `--color-accent-ink`, `--color-accent-secondary` | `#0b2545`, `#081a33`, `#9e470a`, `#7c3606`, `#fffbeb`, `#92400e`, `#0b2545` |
| **Neutrals** | `--color-bg`, `--color-surface`, `--color-surface-muted`, `--color-border`, `--color-border-strong`, `--color-ink`, `--color-muted` | `#f8fafc`, `#ffffff`, `#f1f5f9`, `#dbe2ea`, `#cbd5e1`, `#0f172a`, `#475569` |
| **Semantic** | `--color-success` / `-bg`, `--color-danger` / `-bg`, `--color-warning` / `-bg` | `#166534` / `#dcfce7`, `#991b1b` / `#fee2e2`, `#854d0e` / `#fef9c3` |
| **Typography** | `--font-sans`, `--font-serif`, `--font-mono` | `IBM Plex Sans`, `Source Serif 4`, `IBM Plex Mono` |
| **Fluid Scale** | `--text-h1`, `--text-section`, `--text-card-title`, `--text-body`, `--text-lead`, `--text-eyebrow`, `--text-btn` | `clamp(26px, 2.6vw, 34px)` (scales to `clamp(28px, 2.4vw, 40px)` at `>=1024px`), `clamp(22px, 2vw, 28px)`, `17px`, `15px`, `16px`, `12px`, `15px` |
| **Container** | `--page-pad`, `--page-max`, `--bleed-inset` | Mobile: `20px` / `1180px`; `>=1024px`: `clamp(24px, 4vw, 72px)` / `100%`; `>=1921px`: `--page-max: 1760px` |

### 1.2 Category Themes (`category_themes.json`)

Injected per route onto `<body data-theme="{{ theme.slug }}" style="--color-accent: ...">` (`templates/base.html:L45`):

| Category Slug | Programme | Badge | Primary Accent (`hex`) | Hover / Ink (`hex`) | Soft Fill (`soft_hex`) | Hero Fallback (`hero_fallback`) |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| `junior` | Junior Inventor Initiative | `Classes 6–12` | `#B45309` | `#92400E` | `#FFFBEB` | `#2B2118` |
| `college` | Certified Inventor Fellowship | `UG / PG (Years 1–5)` | `#0F766E` | `#115E59` | `#F0FDFA` | `#132E2C` |
| `faculty` | Certified Inventor Fellowship | *(Academic & Research)* | `#166534` | `#14532D` | `#F0FDF4` | `#142D1E` |
| `professional` | Certified Inventor Fellowship | *(Industry)* | `#9A3412` | `#7C2D12` | `#FFF7ED` | `#1E293B` |

*(Each category also configures `tagline`, `who_this_is_for`, 3 `what_you_will_do` points with Lucide icon keys, `hero_image`, `card_image`, 3 `gallery` images, and `form_hints`.)*

---

## 2. Responsive Layout Architecture (`style.css:L3575-L3733`)

- **Widescreen Full-Bleed System (`>= 1024px`):** Hero panels (`.hero-band--video`, `.category-hero`, `.inst-hero-card`, `.ceo-hero-card`, `.inst-closing-banner`) stretch edge-to-edge (`width: 100vw; margin-left: calc(50% - 50vw)`) with inner padding aligned to `--bleed-inset`. Above `1921px`, max width locks at `1760px` centered.
- **Readable Text Limits:** Paragraphs use `ch` caps (`65ch–75ch`) instead of shrinking page containers.
- **Grids:**
  - Home `.category-grid`: 1 col mobile, 2 cols tablet, 4 cols (`>=1100px`) with equal-height CSS subgrid/grid rows.
  - Institutional grids (`.inst-grid-2`, `.inst-grid-3`, `.inst-step-flow`): `repeat(auto-fit, minmax(260px–280px, 1fr))`, 6-column flow above `1680px`.
  - Registration workspace (`.reg-workspace`): `minmax(0, 1fr)` + `clamp(320px, 24vw, 440px)` sticky summary rail; `.registration-form` capped at `880px`.
  - Admin shell (`.admin-shell`): `240px` sidebar + `minmax(0, 1fr)` fluid workspace (`>=1024px`).

---

## 3. CSS & JavaScript Modules Inventory

| Asset | Size (Bytes) | Loaded On | Behaviour & React Target Equivalent |
| :--- | :---: | :--- | :--- |
| `static/css/style.css` | `68,615` | All pages (`base.html`) | Tokens, layout grids, cards, forms, tables, admin dashboards, `@media (hover: hover)` back buttons -> Split into React theme CSS tokens + per-feature CSS Modules |
| `static/css/motion.css` | `16,435` | `/`, `/about-us`, `/about-ceo`, `/awards` only | `.scroll-progress-bar`, `html.js` scroll reveal states, 3D tilt & flip card transforms, timeline rail, marquee keyframes, strict `prefers-reduced-motion` overrides |
| `static/js/form.js` | `29,846` | `/register/<category>` only | Step wizard (`1–3`), DOB age calc, Junior class fee lookup, GST & coupon summary, Parent OTP send/verify, Employer GSTIN toggle, server draft save (`localStorage` mentioned in file header comment `L8` is **unused**), unsaved switch-category modal -> React `useState`/`react-hook-form` wizard |
| `static/js/motion.js` | `15,227` | `/`, `/about-us`, `/about-ceo`, `/awards` only | Scroll progress bar + <=20px hero parallax (`rAF`), 1.5s cubic ease-out counters, `IntersectionObserver` (`threshold: 0.15`), video env-guarded auto-loader, rotating CEO roles (3s), accessible lightbox dialog, marquee touch pause, fine-pointer 3D tilt, timeline rail progress -> Custom React hooks (`useIntersectionReveal`, `usePrefersReducedMotion`, `useLightbox`) |
| Inline JS (`base.html:L185-L250`) | — | All pages | `.js-history-back` handler, `#programmes` smooth scroll, mobile drawer toggle + Escape/outside-click close |
| Inline JS (`about_ceo.html`, `awards.html`) | — | `/about-ceo`, `/awards` | Category filter chips, progressive "Show more (9)" reveal |
| Inline JS (`payment.html`, `track.html`) | — | `/payment/*`, `/track` | Razorpay Checkout init & verify; Track ID + OTP submit |

> **3D Globe Note:** The earlier 3D rotating dotted globe canvas (`hero-globe.js` / Three.js) has been **completely removed**. Only lightweight CSS 3D pointer-tilt, 3D stat flip tiles (`about_ceo.html`), and two static Lucide icons (`file-text`, `globe`) beside the CEO portrait remain.

---

## 4. Content JSON Files & "To Be Confirmed" Inventory

| Content File | Size (Bytes) | Sections / Items | Confirmed vs `To be confirmed` Items |
| :--- | :---: | :--- | :--- |
| `content/site.json` | `1,223` | SEO defaults, brand strings, nav labels | Clean (0 TBC items) |
| `content/about.json` | `6,415` | Intro, `at_a_glance` (3 stats), highlights, `who_we_are`, 6-step `innovation_model`, `why_hnnoix`, `ecosystem`, 5 `standards_badges`, 3 `pillars` | Clean (0 TBC items) |
| `content/about_ceo.json` | `28,465` | Hero, 4 stats, 3 roles, `credential_groups`, 4-item `career_timeline`, `events` (`69+` entries across categories), `media_highlights`, `moments` | **7 TBC items:** `1` hidden `education` group (`L152-L162`: `"detail": "To be confirmed"`) + **`6` events** (`iit-roorkee`, `bfgi-convocation`, `uem-jaipur`, `aicte-colleges`, `national-ip-awards`, `cpu-kota-bfgi-mous`) with `"date_display": "To be confirmed"` (`L471-L531`) |
| `content/awards.json` | `11,809` | Intro, `media_categories`, `gallery` (12 items), `media_clippings`, `highlights_grid` | **8 TBC items:** 8 `gallery` entries (`L65-L121`) have `"caption": "Caption to be confirmed"` & `"caption_confirmed": false` (hidden by `_marquee.html:L19`) |
| `content/contact.json` | `4,640` | Intro, 3 `desks`, 4 `help_categories`, `collaboration_areas`, `talks_across_india`, 7 `interest_options`, `offices`, `form` config | Clean (0 TBC items) |

---

## 5. Accessibility, Responsive & Performance Status

- **Offline / Font Console Defect (`test_qa_13_1`):** In environments blocking Google Fonts (`fonts.googleapis.com`), Chromium and WebKit emit 4 `ERR_NAME_NOT_RESOLVED` console errors (non-blocking due to `media="print"` async load, fallback system fonts still render). Self-hosting fonts in Vite (`@fontsource/ibm-plex-sans`, etc.) eliminates this completely.
- **Axe WCAG 2.1 AA Scan Defect (`test_qa_13_2`):** Fails on home page because `IntersectionObserver` triggers a 500ms `opacity: 0 -> 1` CSS fade on `.reveal-up` category cards; axe scans immediately after page load catch semi-transparent text (`1.56:1`–`2.01:1` measured mid-fade) and fail `color-contrast`.
- **Circled Back-Button Geometry Defects (`test_qa_13_5`, `test_qa_13_6`):** QA tests expect `.ui-back-circle` `36x36` on policy/track (`actual: 40x40`) and `heroLeftDiff <= 1` on `/register/junior` (`actual: 51px` difference between category back pill and full-bleed hero edge at 1280px).
- **Firefox Playwright Launch:** Headless Firefox binary (`firefox-1572`) failed to launch cleanly in this Windows environment during `pytest`.
- **Lighthouse Mobile/Desktop Scores:** **Unknown** (cannot run live online Lighthouse audit against deployed URL in offline sandbox; `test_qa_14_performance.py` passed 10,000-row admin pagination `< 1.5s` and 50/200 concurrent user tests locally).
