# 04 — Backend API and Business Logic

## 1. Endpoint Inventory (`54` Application Endpoints + `/static`)

### 1.1 Public HTML & JSON Endpoints (`routes/public.py`)

| Method | Path | Handler | Auth / Guard | Key Request Inputs | Response / Status Codes | CSRF |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `GET` | `/` | `index` (`L111`) | Public | None | `200` HTML (`index.html`) | N/A |
| `GET` | `/privacy` | `privacy_policy` (`L198`) | Public | None | `200` HTML (`policy_privacy.html`) | N/A |
| `GET` | `/terms` | `terms_page` (`L203`) | Public | None | `200` HTML (`policy_terms.html`) | N/A |
| `GET` | `/refund-policy` | `refund_policy_page` (`L208`) | Public | None | `200` HTML (`policy_refund.html`) | N/A |
| `GET` | `/about` | `about_redirect` (`L213`) | Public | None | `301` -> `/about-us` | N/A |
| `GET` | `/about-us` | `about_us` (`L218`) | Public | None | `200` HTML (`about.html`) | N/A |
| `GET` | `/about-ceo` | `about_ceo` (`L226`) | Public | None | `200` HTML (`about_ceo.html`) | N/A |
| `GET` | `/awards` | `awards` (`L232`) | Public | None | `200` HTML (`awards.html`) | N/A |
| `GET, POST` | `/contact` | `contact` (`L247`) | Public; POST: honeypot (`website`), rate limit (`5/hr`), optional CAPTCHA | `full_name`, `email`, `phone`, `organisation`, `interest`, `message`, `consent` | `200` HTML (with ref code); `400` validation/honeypot; `429` rate limit | Enforced (`Flask-WTF`) |
| `GET, POST` | `/register/<category>` | `register` (`L415`) | Public; POST: rate limit (`15/hr` default), optional CAPTCHA, Junior OTP check | Category-specific form + `id_card_file` (College multipart) + `?draft=<token>` | `302` -> `/payment/<id>` on submit; `200` form; `400` errors; `404` bad category; `429` rate limit | Enforced |
| `POST` | `/api/otp/send` | `send_mobile_otp` (`L629`) | Public; rate limit (`10/hr`) | JSON `{"mobile": "9..."}` | `200` `{"sent", "provider", "expires_in_minutes", ("sandbox_code")}`; `400`; `429` | `X-CSRFToken` |
| `POST` | `/api/otp/verify` | `verify_mobile_otp` (`L654`) | Public | JSON `{"mobile", "code"}` | `200` / `400` `{"verified": bool, "message"}` | `X-CSRFToken` |
| `POST` | `/api/coupons/validate` | `validate_coupon_api` (`L670`) | Public | JSON `{"category", "student_class", "coupon_code"}` | `200` breakdown dict; `400` invalid coupon/cat; `404` missing programme | `X-CSRFToken` |
| `POST` | `/api/drafts/save` | `save_draft_api` (`L699`) | Public | JSON `{"category", "draft_token", "current_step", "fields"}` | `200` `{"draft_token", "resume_url"}`; `400` | `X-CSRFToken` |
| `GET` | `/payment/<registration_id>` | `payment` (`L740`) | Public (knows Reg ID) | Path `registration_id` | `200` HTML (`payment.html`); `404` | N/A |
| `POST` | `/api/payments/create-order` | `create_payment_order_api` (`L794`) | Public; rate limit (`20/hr`), optional CAPTCHA | JSON/form `{"registration_id"}` | `201` Razorpay order details; `400` already paid / config missing; `404`; `429` | `X-CSRFToken` |
| `POST` | `/api/payments/verify` | `verify_payment_api` (`L832`) | Public + Razorpay HMAC-SHA256 | JSON/form `razorpay_order_id`, `razorpay_payment_id`, `razorpay_signature` | `200` `{"status": "Paid"}`; `400` invalid HMAC / transition | `X-CSRFToken` |
| `POST` | `/api/webhooks/razorpay` | `razorpay_webhook` (`L860`) | Signed `X-Razorpay-Signature` HMAC | Raw Razorpay JSON webhook | `200` `processed`/`already_processed`; `400` bad JSON; `401` invalid sig; `404` unknown order | **Exempt** (`app.py:L31`) |
| `GET` | `/confirmation/<registration_id>` | `confirmation` (`L883`) | Public (knows Reg ID) | Path `registration_id` | `200` HTML (`confirmation.html`); `404` | N/A |
| `GET` | `/track` | `track_registration_page` (`L929`) | Public (details unlocked only via session OTP) | Query `?registration_id=` | `200` HTML (`track.html`) | N/A |
| `POST` | `/api/track/send-otp` | `track_send_otp` (`L969`) | Public; rate limit (`10/hr`) | JSON `{"registration_id"}` | `200` `{"sent", "masked_contact", ...}`; `400`; `404`; `429` | `X-CSRFToken` |
| `POST` | `/api/track/verify` | `track_verify_otp` (`L1004`) | Public | JSON `{"registration_id", "code"}` | `200` sets session; `400` | `X-CSRFToken` |
| `GET` | `/track/receipt/<registration_id>` | `download_receipt` (`L1025`) | Session `tracked_registration_id` match + `Paid` | Path `registration_id` | `200` HTML (`receipt.html`); `302` -> `/track` if unverified; `404` if not Paid | N/A |
| `POST` | `/api/cron/payment-reminders` | `cron_payment_reminders` (`L1067`) | `Authorization: Bearer <CRON_SECRET>` or `X-Cron-Secret` | None | `200` `{"dispatched": int, "items": [...]}`; `401` | **Exempt** (`app.py:L32`) |

### 1.2 Admin Auth, HTML Dashboards & Admin APIs (`routes/admin.py`)

| Method | Path | Permission (`auth_service.py`) | Purpose / Notes | Status Codes |
| :--- | :--- | :--- | :--- | :--- |
| `GET, POST` | `/admin/login` | Public -> Staff | Password verify + rate limit (`10/15m`) + session clear/rotate; privileged roles redirect to MFA | `200`, `302`, `401`, `429` |
| `GET, POST` | `/admin/mfa/setup` | `pending_mfa_user_id` session | TOTP secret setup & verification; sets `mfa_verified=True` | `200`, `302`, `401` |
| `GET, POST` | `/admin/mfa` | `pending_mfa_user_id` session | 6-digit TOTP check (`valid_window=1` +/-30s) | `200`, `302`, `401` |
| `POST` | `/admin/logout` | Any staff | Audit log + `flask_session.clear()` | `302` -> `/admin/login` |
| `GET` | `/admin/overview` | `view_overview` | KPI cards & bar charts (`date_from`, `date_to`) | `200`, `401`, `403` |
| `GET` | `/admin` | Authenticated (`Viewer`->Overview, `Finance`->Finance) | Paginated registrations (`15/page`), multi-filter & sort | `200`, `302`, `401` |
| `POST` | `/admin/registrations/bulk` | `update_enrolment_status` (+ `export_data` if exporting) | Bulk `confirm`, `assign_batch`, `send_email`, `export_csv`/`xlsx` | `302`, `401`, `403` |
| `GET` | `/admin/registrations/<registration_id>` | `view_registration_detail` | Detail view, duplicate banner, audits, notes, docs; logs `minor_record_view` if `junior` | `200`, `401`, `403`, `404` |
| `POST` | `/admin/registrations/<registration_id>/notes` | `update_enrolment_status` | Adds `RegistrationNote` + audit entry | `302`, `404` |
| `GET` | `/admin/documents/<int:doc_id>` | `view_registration_detail` | Downloads ID card file + logs `document_viewed` | `200`, `404` |
| `POST` | `/admin/update-status/<registration_id>` | `update_enrolment_status` | Form status update (reason >= 3 chars); triggers waitlist promotion if Confirmed seat freed | `302`, `404` |
| `GET` | `/admin/finance` | `view_finance` | Orders, KPI totals, waivers, refunds (minor PII masked for `Finance User`) | `200`, `401`, `403` |
| `POST` | `/admin/finance/waiver/<registration_id>` | `record_waiver` | Records `Scholarship`/`Waiver` (`reason` >= 5 chars) + links `reg.waiver_id` | `302`, `404` |
| `POST` | `/admin/finance/reconcile/<int:order_id>` | `view_finance` | Toggles `PaymentOrder.reconciled` (`Settled`/`Pending`) | `302`, `404` |
| `POST` | `/admin/finance/refund/<registration_id>` | `manage_refunds` | Initiates `Full`/`Partial` refund -> sets payment status `Refund Initiated` | `302`, `404` |
| `POST` | `/admin/finance/refund/<int:refund_id>/decision` | `manage_refunds` | `approve` (`Refunded`/`Partially Refunded`) or `reject` (restores `Paid`) | `302` |
| `GET, POST` | `/admin/batches` | `manage_batches` | Create cohort + list occupancy/waitlists | `200`, `401`, `403` |
| `POST` | `/admin/batches/<int:batch_id>/promote` | `manage_batches` | Manual waitlist promotion for eligible Paid/waived candidate | `302` |
| `GET` | `/admin/batches/<int:batch_id>/roster` | `export_data` | Redirects to `/admin/export?scope=registrations&batch_id=...` | `302` |
| `GET, POST` | `/admin/programmes` | `manage_programmes` | Versioned fee update (`v+1`, old row `is_active=False`), coupon creation, refund policy update | `200`, `401`, `403` |
| `GET, POST` | `/admin/communications` | `manage_communications` | Edit `EmailTemplate` subject/intro; view last `100` `EmailLog` entries | `200`, `401`, `403` |
| `GET` | `/admin/export` | `export_data` | Stream CSV (`utf-8-sig`) or XLSX; `include_sensitive=1` allowed ONLY for `Super Admin`/`Academy Admin` | `200`, `400`, `401`, `403` |
| `GET` | `/admin/audit-logs` | `view_audit_logs` | Filterable latest `250` `AuditLog` entries (`Super Admin` only) | `200`, `401`, `403` |
| `GET, POST` | `/admin/staff` | `manage_staff_roles` | Create staff account (min 8-char pwd) or update role (`Super Admin` only) | `200`, `401`, `403` |
| `GET` | `/admin/messages` | `view_contact_messages` | Triage inbox (`New`, `In progress`, `Closed`), search & interest filters | `200`, `401`, `403` |
| `POST` | `/admin/messages/<int:msg_id>/status` | `manage_contact_messages` | Update contact message status + `admin_notes` | `302`, `400`, `404` |
| `GET` | `/admin/api/overview` | `view_overview` | JSON overview analytics KPIs & charts | `200`, `401`, `403` |
| `GET` | `/admin/api/registrations` | `view_registrations` | JSON list of role-sanitized registrations | `200`, `401`, `403` |
| `GET` | `/admin/api/registrations/<registration_id>` | `view_registration_detail` | JSON registration detail + logs `minor_record_view` if Junior | `200`, `401`, `403`, `404` |
| `POST` | `/admin/api/registrations/<registration_id>/status` | `update_enrolment_status` | JSON `{"enrolment_status", "reason"}` update (no waitlist trigger here vs HTML handler) | `200`, `400`, `401`, `403`, `404` |
| `GET` | `/admin/api/finance` | `view_finance` | JSON finance list (`Finance User` gets Junior minor PII redacted) | `200`, `401`, `403` |
| `GET` | `/admin/api/audit-logs` | `view_audit_logs` | JSON latest `250` audit log records (`Super Admin` only) | `200`, `401`, `403` |
| `GET` | `/admin/api/messages` | `view_contact_messages` | JSON contact inquiries (`status` query filter) | `200`, `401`, `403` |

*(All `routes/admin.py` HTML & JSON POST mutations use `Flask-WTF` CSRF protection.)*

---

## 2. Core Business Rules & Enforcement Files

### 2.1 Programmes, Fees, GST, Coupons & Price Locking
- **Fee Lookup & Locking:** `db.get_programme_config()` (`db.py:L447-L474`) reads active `Programme` rows (`junior` `6-8` = `9000`, `junior` `9-12` = `12000`, `college` = `18000`, `faculty` = `24000`, `professional` = `30000`, all `3 months`). On registration submit (`routes/public.py:L571-L582`), `fee`, `base_fee`, `discount_amount`, `gst_rate`, `gst_amount`, and `gst_treatment` are snapshotted onto `Registration`.
- **Fee Versioning:** Updating a fee in `/admin/programmes` (`routes/admin.py:L1304-L1318`) marks the old row `is_active = False` and inserts a new row with `version + 1`, keeping existing registrations unaffected.
- **Coupons & GST:** `services/fee_service.py:L10-L70` validates active coupons (`percent` or `flat`, clamped `[0, base_fee]`, checks `applicable_category` and `max_uses`). Seeded coupons (`db.py:L187-L205`): `HNX10` (`10%`), `EARLY500` (`₹500` flat). Under `GST_TREATMENT="inclusive"` (default `config.py:L70`), `total_payable = net_amount` and `gst_amount = round(total_payable - total_payable / (1 + gst_rate / 100))`.

### 2.2 Registration Field Validation (`schemas/registration.py`)
- **Indian Mobile (`L53`, `L97-L105`):** `^[6-9]\d{9}$` (applied to `parent_mobile`, `emergency_contact`, `mobile`, `whatsapp_number`).
- **Email (`L52`, `L86-L94`):** Lowercased & trimmed; regex `^[^\s@]+@[^\s@]+\.[^\s@]+$`. **Defect found by QA:** Allows consecutive dots (`double..dots@example.com`) and lengths >180 chars (`test_qa_01_validation.py` fails).
- **DOB & Class Age Consistency:** `parse_dob_and_age` (`L58-L74`) requires past `YYYY-MM-DD`.
  - **Junior (`L263-L275`):** `student_class` in `6..12`; `min_age = cls + 3`, `max_age = min(20, cls + 9)`; `parent_consent`, `terms_accepted`, `refund_policy_accepted`, `declaration_accepted` all required (`v1.0` + UTC timestamp). Also requires verified `parent_mobile` OTP if `Config.PARENT_OTP_REQUIRED` (`routes/public.py:L507-L510`).
  - **College (`L298-L368`):** Age `15..60`, `year` `1..5`, `expected_graduation_year` `2025..2033`, `enrolment_number` min 3 chars; optional/required College ID upload checked for `.pdf/.jpg/.jpeg/.png`, `<= 5 MB`, and magic header bytes (`services/storage_service.py:L21-L69`).
  - **Faculty (`L413-L454`):** `years_of_experience` `0..70`; if email domain is in `CONSUMER_EMAIL_DOMAINS` (`gmail.com`, `yahoo.com`, `hotmail.com`, `outlook.com`, `rediffmail.com`), `employee_id` becomes mandatory.
  - **Professional (`L487-L553`):** `industry_sector` whitelist, `linkedin_url` must start with `http://` or `https://` if set; if `employer_sponsoring` is true, requires `sponsor_company_name`, 15-char GSTIN (`^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}$`), and `sponsor_billing_contact`.
- **Note on Mass Assignment:** `routes/public.py:L571-L594` explicitly constructs `Registration(...)` from validated fields and ignores any client-submitted `fee`, `payment_status`, or `registration_id`.

### 2.3 Race-Safe Registration ID Generation (`db.py:L499-L526`)
- Prefixes (`db.py:L26-L31`): `junior` -> `HNX-JR-####`, `college` -> `HNX-CS-####`, `faculty` -> `HNX-FR-####`, `professional` -> `HNX-IP-####`.
- `generate_registration_id(session, category)` runs inside the active registration DB transaction: executes atomic SQL `UPDATE registration_sequences SET last_number = last_number + 1 WHERE category = :category` (acquiring row/write lock until commit/rollback), then selects `prefix, last_number` and formats `{prefix}-{last_number:04d}`.

---

## 3. Payment & Enrolment Lifecycle (`services/status_machine.py`)

### 3.1 Payment Status Transitions (`ALLOWED_PAYMENT_TRANSITIONS`, `L37-L45`)

| Current Status | Allowed Next Statuses | Set By |
| :--- | :--- | :--- |
| `Started` | `Payment Pending`, `Payment Failed`, `Paid` | Order creation / Razorpay webhook or checkout HMAC verify |
| `Payment Pending` | `Payment Failed`, `Paid` | Razorpay webhook or `/api/payments/verify` ONLY |
| `Payment Failed` | `Payment Pending`, `Paid` | Retry order creation / verified payment |
| `Paid` | `Refund Initiated`, `Partially Refunded`, `Refunded` | Finance / Super Admin refund workflow |
| `Refund Initiated` | `Partially Refunded`, `Refunded` | Finance / Super Admin decision (`reject` manually reverts to `Paid` in `routes/admin.py:L1143-L1144`) |
| `Partially Refunded` | `Refunded` | Finance / Super Admin |
| `Refunded` | *(terminal)* | — |

- **Webhook Idempotency & Security (`services/payment_service.py:L174-L254`):** Verifies `X-Razorpay-Signature` HMAC-SHA256 using `RAZORPAY_WEBHOOK_SECRET`, parses `event_id` (`X-Razorpay-Event-Id` -> `payload.id` -> SHA-256 of body), skips duplicates via `webhook_events.event_id` unique check, and executes `mark_order_paid_from_verification()`. **Defect noted by QA:** webhook does not currently re-validate `amount_paise` / `currency` in `payment.entity` against `PaymentOrder.amount_paise` (`test_qa_4_2` fails), and failed signatures return `401` without inserting an `AuditLog` (`test_qa_4_1` fails).

### 3.2 Enrolment Status Transitions (`ALLOWED_ENROLMENT_TRANSITIONS`, `L27-L34`)

| Current Status | Allowed Next Statuses | Guardrail |
| :--- | :--- | :--- |
| `Submitted` | `Under Verification`, `Confirmed`, `Waitlisted`, `Cancelled` | Moving to `Confirmed` **blocked** unless `payment_status == 'Paid'` OR `waiver_id is not None` (`L72-L76`) |
| `Under Verification` | `Confirmed`, `Waitlisted`, `Cancelled` | Requires Paid or Waiver for `Confirmed` |
| `Confirmed` | `Completed`, `Cancelled`, `Waitlisted` | Moving `Confirmed` -> `Cancelled`/`Waitlisted` in UI handler triggers auto-waitlist promotion (`routes/admin.py:L867-L875`) |
| `Waitlisted` | `Under Verification`, `Confirmed`, `Cancelled` | Requires Paid or Waiver + batch capacity for `Confirmed` |
| `Completed` | *(terminal)* | — |
| `Cancelled` | *(terminal)* | — |
