# 05 — Database Schema and Data

## 1. Engine & Connection Configuration

- **URL Resolution (`config.py:L38-L54`):**
  1. `DATABASE_URL` env var (auto-rewrites `postgres://` and `postgresql://` prefixes to `postgresql+psycopg://` for SQLAlchemy + `psycopg` v3).
  2. `HNNOIX_DB_PATH` -> `sqlite:///<path>`.
  3. `VERCEL` truthy -> `sqlite:////tmp/hnnoix.db` *(ephemeral fallback risk — flagged in `test_qa_15_2`)*.
  4. Default local fallback -> `sqlite:///<repo>/hnnoix.db`.
- **SQLAlchemy Pooling (`db.py:L46-L59`):** `pool_pre_ping=True`; for SQLite adds `check_same_thread=False` and `timeout=15`; session factory configured with `autoflush=False, expire_on_commit=False`.

---

## 2. Entity-Relationship Diagram (All `20` ORM Models)

```mermaid
erDiagram
    programmes {
        int id PK
        string programme
        string category
        string class_group
        int fee
        int version
        bool is_active
    }
    registration_sequences {
        string category PK
        string prefix UK
        int last_number
    }
    batches {
        int id PK
        string code UK
        string programme
        int capacity
        bool auto_promote_waitlist
    }
    waivers {
        int id PK
        string registration_id
        string waiver_type
        int amount
        int approved_by_id FK
    }
    staff_users {
        int id PK
        string email UK
        string role
        bool mfa_enabled
        bool is_active
    }
    registrations {
        int id PK
        string registration_id UK
        string category
        int fee
        string payment_status
        string enrolment_status
        int waiver_id FK
        int batch_id FK
        string receipt_number UK
    }
    payment_orders {
        int id PK
        string registration_id
        string gateway_order_id UK
        string gateway_payment_id UK
        int amount_paise
        string status
        bool reconciled
    }
    refund_requests {
        int id PK
        string registration_id
        int payment_order_id FK
        int amount
        string status
    }
    registration_documents {
        int id PK
        string registration_id
        string stored_path
        int size_bytes
    }
    registration_notes {
        int id PK
        string registration_id
        int author_id FK
        text note
    }
    email_logs {
        int id PK
        string registration_id
        string template_name
        string status
        int reminder_hour
    }
    audit_logs {
        int id PK
        int actor_id FK
        string action
        string record_type
        string record_id
    }

    staff_users ||--o{ waivers : "approves"
    staff_users ||--o{ audit_logs : "actor"
    staff_users ||--o{ registration_notes : "authors"
    waivers |o--o{ registrations : "waives_fee"
    batches |o--o{ registrations : "assigns"
    registrations ||--o{ payment_orders : "orders (logical reg_id)"
    payment_orders |o--o{ refund_requests : "refunds"
    registrations ||--o{ registration_documents : "uploads (logical reg_id)"
    registrations ||--o{ registration_notes : "notes (logical reg_id)"
    registrations ||--o{ email_logs : "notifies (logical reg_id)"
```

*(Standalone tables without foreign keys: `webhook_events`, `rate_limit_hits`, `registration_drafts`, `otp_challenges`, `coupons`, `email_templates`, `policy_settings`, `contact_messages`.)*

---

## 3. Complete Table Inventory (`models.py:L26-L361`)

| # | Table | Key Columns & Constraints | FKs / Indexes | Local `hnnoix.db` Row Count |
| :-: | :--- | :--- | :--- | :---: |
| 1 | `programmes` | `id` PK, `programme`, `category`, `class_group`, `fee`, `duration`, `gst_rate` (18.0), `gst_treatment`, `effective_from`, `version`, `updated_by_email`, `is_active`, `created_at` | Index: `category` | `5` |
| 2 | `registration_sequences` | `category` PK, `prefix` UK, `last_number` | PK: `category` | `4` |
| 3 | `registrations` | `id` PK, `registration_id` UK, `category`, `programme`, `fee`, `base_fee`, `discount_amount`, `coupon_code`, `gst_rate`, `gst_amount`, `gst_treatment`, `refund_policy_accepted`, `receipt_number` UK, `full_name`, `dob`, `age`, `email`, `mobile`, `form_data` (JSON text), `consent_version`, `consent_timestamp`, `payment_status`, `enrolment_status`, `created_at` (str), `updated_at` (str) | FKs: `waiver_id -> waivers.id`, `batch_id -> batches.id`. Indexes: `registration_id`, `category`, `email`, `mobile`, `payment_status`, `enrolment_status`, `batch_id` | `4` *(demo)* |
| 4 | `staff_users` | `id` PK, `email` UK, `full_name`, `role`, `password_hash`, `totp_secret`, `mfa_enabled`, `is_active`, `created_at`, `last_login_at` | Indexes: `email`, `role` | `1` *(bootstrap)* |
| 5 | `audit_logs` | `id` PK, `actor_id`, `actor_email`, `actor_role`, `action`, `record_type`, `record_id`, `old_value`, `new_value`, `reason`, `ip_address`, `created_at` | FK: `actor_id -> staff_users.id`. Indexes: `action`, `record_id`, `created_at` | `1` |
| 6 | `payment_orders` | `id` PK, `registration_id`, `provider`, `gateway_order_id` UK, `gateway_payment_id` UK, `amount_paise`, `currency`, `status`, `reconciled`, `settlement_status`, `raw_payload`, `created_at`, `updated_at` | Logical ref `registration_id`. Indexes: `registration_id`, `gateway_order_id` | `0` |
| 7 | `webhook_events` | `id` PK, `provider`, `event_id` UK, `event_type`, `payload_hash`, `status`, `processed_at` | Index: `event_id` | `0` |
| 8 | `waivers` | `id` PK, `registration_id`, `waiver_type`, `amount`, `reason`, `reference_code`, `approved_by_id`, `approved_by_email`, `created_at` | FK: `approved_by_id -> staff_users.id`. Index: `registration_id` | `0` |
| 9 | `rate_limit_hits` | `id` PK, `bucket_key`, `created_at` | Indexes: `bucket_key`, `created_at` | `1` |
| 10 | `registration_drafts` | `draft_token` PK, `category`, `current_step`, `draft_data`, `created_at`, `updated_at` | Index: `category` | `0` |
| 11 | `otp_challenges` | `id` PK, `purpose`, `identifier`, `target_contact`, `otp_hash`, `verified`, `attempts`, `expires_at`, `created_at` | Indexes: `purpose`, `identifier` | `0` |
| 12 | `coupons` | `id` PK, `code` UK, `discount_type`, `discount_value`, `applicable_category`, `is_active`, `max_uses`, `used_count`, `created_at` | Index: `code` | `2` |
| 13 | `registration_documents` | `id` PK, `registration_id`, `doc_type`, `original_filename`, `stored_path`, `mime_type`, `size_bytes`, `uploaded_at` | Index: `registration_id` | `0` |
| 14 | `email_logs` | `id` PK, `registration_id`, `recipient_email`, `template_name`, `subject`, `body_preview`, `provider`, `status`, `reminder_hour`, `created_at` | Indexes: `registration_id`, `reminder_hour` | `0` |
| 15 | `batches` | `id` PK, `code` UK, `name`, `programme`, `category`, `mode`, `start_date`, `end_date`, `capacity`, `auto_promote_waitlist`, `is_active`, `created_at` | Index: `code` | `2` |
| 16 | `registration_notes` | `id` PK, `registration_id`, `author_id`, `author_email`, `author_role`, `note`, `created_at` | FK: `author_id -> staff_users.id`. Index: `registration_id` | `0` |
| 17 | `refund_requests` | `id` PK, `registration_id`, `payment_order_id`, `amount`, `refund_type`, `reason`, `status`, `requested_by_email`, `approved_by_email`, `gateway_refund_id`, `created_at`, `updated_at` | FK: `payment_order_id -> payment_orders.id`. Index: `registration_id` | `0` |
| 18 | `email_templates` | `id` PK, `template_key` UK, `subject_template`, `body_intro`, `is_active`, `updated_by_email`, `updated_at` | Index: `template_key` | `3` |
| 19 | `policy_settings` | `key` PK, `value`, `version`, `updated_by_email`, `updated_at` | PK: `key` | `1` |
| 20 | `contact_messages` | `id` PK, `reference_code` UK, `full_name`, `email`, `phone`, `organisation`, `interest`, `message`, `routed_to`, `consent_given`, `email_delivery_status`, `status`, `admin_notes`, `ip_address`, `created_at`, `updated_at` | Indexes: `reference_code`, `email`, `interest`, `status`, `created_at` | `0` |
| — | `alembic_version` | `version_num` | Managed by Alembic | `1` (`0003_phase3_admin_dashboards`) |

*(Note: Seeded personal data in `registrations` (`db.py:L293-L423`) uses strictly `.invalid` demo records (`HNX-JR-0001`, `HNX-CS-0001`, `HNX-FR-0001`, `HNX-IP-0001`). Production live database row counts in Vercel/Supabase/Neon are **Unknown** from repo access.)*

---

## 4. Alembic Migrations History & Schema Drift Findings

| Revision | Parent | Scope |
| :--- | :--- | :--- |
| `0001_phase1_initial` | `None` | Creates `programmes`, `registration_sequences`, `staff_users`, `waivers`, `registrations`, `audit_logs`, `payment_orders`, `webhook_events`, `rate_limit_hits` (with idempotent `has_table` checks). |
| `0002_phase2_public_experience` | `0001` | Adds 8 pricing/receipt columns to `registrations`; creates `registration_drafts`, `otp_challenges`, `coupons`, `registration_documents`, `email_logs`. |
| `0003_phase3_admin_dashboards` | `0002` | Creates `batches`, `registration_notes`, `refund_requests`, `email_templates`, `policy_settings`; extends `programmes` versioning, `registrations.batch_id`, and `payment_orders` settlement flags. |
| `0004_contact_messages` | `0003` | Creates `contact_messages` table + 5 indexes. |

### Observed Schema Drift Issues
1. **Runtime `create_all()` vs Alembic (`db.py:L140` & `hnnoix.db`):** Because `app.py` calls `init_db()` -> `Base.metadata.create_all()` at startup, `hnnoix.db` already has the `contact_messages` table even though its `alembic_version` still points to `0003_phase3_admin_dashboards`.
2. **Constraint Drift Reported by `alembic check` (`test_qa_10_1` failure):** Running `alembic upgrade head` on a clean DB then `alembic check` fails because `models.py` declares `index=True` on `registrations.batch_id`, `unique=True` on `registrations.receipt_number`, and `ForeignKey("batches.id")` on `registrations.batch_id`, whereas migrations `0002` / `0003` omitted those constraints when running `op.add_column(...)`.

---

## 5. Seed Data (`db.py:L145-L270`)

| Table | Seeded Records |
| :--- | :--- |
| `programmes` | 5 active rows: `junior` `6-8` (`₹9,000`), `junior` `9-12` (`₹12,000`), `college` (`₹18,000`), `faculty` (`₹24,000`), `professional` (`₹30,000`), all `3 months`. |
| `registration_sequences` | 4 rows (`junior` `HNX-JR`, `college` `HNX-CS`, `faculty` `HNX-FR`, `professional` `HNX-IP`). |
| `registrations` | 4 fictional `.invalid` demo records if empty. |
| `staff_users` | 1 bootstrap `Super Admin` using `Config.BOOTSTRAP_ADMIN_EMAIL` / `BOOTSTRAP_ADMIN_PASSWORD` (`****`). |
| `coupons` | `HNX10` (10% off, `all`), `EARLY500` (₹500 flat off, `all`). |
| `batches` | `HNX-2026-JR-01` (cap 30, auto-promote ON), `HNX-2026-FE-01` (cap 40, auto-promote OFF). |
| `email_templates` | `registration_received`, `payment_receipt`, `payment_reminder`. |
| `policy_settings` | `refund_policy_text` (`v1`). |

---

## 6. SQLite -> PostgreSQL & Django Migration Risks

| Risk Area | Current Detail | PostgreSQL / Django Mitigation |
| :--- | :--- | :--- |
| **String Timestamps on `registrations`** | `created_at`, `updated_at`, `consent_timestamp` on `Registration` are `String(40)` (`"YYYY-MM-DD HH:MM:SS"`), while newer tables use `DateTime(timezone=True)`. | Convert to `DateTimeField(timezone=True)` in PostgreSQL/Django and normalize legacy string timestamps via ETL script. |
| **JSON Blob in `registrations.form_data` & `raw_payload`** | Stored as `Text` JSON strings (`models.py:L79,L141`). `state` filtering in `routes/admin.py:L482-L492` loads all matching rows into Python memory and parses JSON per row. | Use PostgreSQL `JSONField` (`jsonb`) with GIN index or extract indexed `state`/`city` columns. |
| **Logical Foreign Keys via `registration_id` String** | `PaymentOrder`, `Waiver`, `RegistrationDocument`, `RegistrationNote`, `EmailLog`, and `RefundRequest` reference `registration_id` (`String(32)`) without DB `FOREIGN KEY` constraints (`models.py:L132,L166,L237,L252,L288,L302`). | Add proper `ForeignKey(Registration, to_field="registration_id")` (or integer PK FK) in Django models after checking orphan safety. |
| **Duplicate Case-Insensitive Emails** | SQLite `LIKE` is ASCII case-insensitive; PostgreSQL `LIKE` is case-sensitive (`routes/admin.py` uses `func.lower().like()`). Email uniqueness isn't enforced on `registrations`. | Keep `db_index=True`, use `icontains` in Django ORM (or PostgreSQL `citext`). |
| **Row-Lock Concurrency on Sequences** | `generate_registration_id` relies on `UPDATE ...` lock until commit (`db.py:L511-L526`). | In PostgreSQL/Django, keep `select_for_update()` inside `@transaction.atomic` or use PostgreSQL native `SEQUENCE` + formatting. |

---

## 7. Proposed Django Models Structure (`backend/apps/*/models.py`)

```python
# apps/registrations/models.py (proposed mapping)
class Programme(models.Model):
    programme = models.CharField(max_length=120)
    category = models.CharField(max_length=40, db_index=True)
    class_group = models.CharField(max_length=20)
    fee = models.PositiveIntegerField()
    duration = models.CharField(max_length=40)
    gst_rate = models.DecimalField(max_digits=5, decimal_places=2, default=18)
    gst_treatment = models.CharField(max_length=20, default="inclusive")
    effective_from = models.DateField(null=True, blank=True)
    version = models.PositiveIntegerField(default=1)
    updated_by_email = models.EmailField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

class RegistrationSequence(models.Model):
    category = models.CharField(max_length=40, primary_key=True)
    prefix = models.CharField(max_length=16, unique=True)
    last_number = models.PositiveIntegerField(default=0)

class Batch(models.Model): ...
class Registration(models.Model):
    registration_id = models.CharField(max_length=32, unique=True, db_index=True)
    # Use models.JSONField() for form_data and models.DateTimeField() for timestamps
    # Explicit ForeignKey to Batch and Waiver
# Plus apps/finance (PaymentOrder, WebhookEvent, Waiver, RefundRequest, Coupon)
# Plus apps/accounts (StaffUser extending AbstractBaseUser, AuditLog)
# Plus apps/comms (OtpChallenge, EmailTemplate, EmailLog, ContactMessage, PolicySetting, RateLimitHit, RegistrationDraft, RegistrationDocument)
```
