"""Phase 1 initial schema: programmes, registrations, sequences, staff, audit, payments, webhooks, waivers, rate limits.

Revision ID: 0001_phase1_initial
Revises:
Create Date: 2026-12-09
"""

from alembic import op
import sqlalchemy as sa

revision = "0001_phase1_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if not inspector.has_table("programmes"):
        op.create_table(
            "programmes",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("programme", sa.String(120), nullable=False),
            sa.Column("category", sa.String(40), nullable=False, index=True),
            sa.Column("class_group", sa.String(20), nullable=False),
            sa.Column("fee", sa.Integer(), nullable=False),
            sa.Column("duration", sa.String(40), nullable=False),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
    else:
        prog_cols = {c["name"] for c in inspector.get_columns("programmes")}
        if "is_active" not in prog_cols:
            op.add_column("programmes", sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()))
        if "created_at" not in prog_cols:
            op.add_column("programmes", sa.Column("created_at", sa.DateTime(timezone=True), nullable=True))

    if not inspector.has_table("registration_sequences"):
        op.create_table(
            "registration_sequences",
            sa.Column("category", sa.String(40), primary_key=True),
            sa.Column("prefix", sa.String(16), nullable=False, unique=True),
            sa.Column("last_number", sa.Integer(), nullable=False, server_default="0"),
        )

    if not inspector.has_table("staff_users"):
        op.create_table(
            "staff_users",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("email", sa.String(180), nullable=False, unique=True, index=True),
            sa.Column("full_name", sa.String(120), nullable=False),
            sa.Column("role", sa.String(50), nullable=False, index=True),
            sa.Column("password_hash", sa.String(255), nullable=False),
            sa.Column("totp_secret", sa.String(64), nullable=True),
            sa.Column("mfa_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        )

    if not inspector.has_table("waivers"):
        op.create_table(
            "waivers",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("registration_id", sa.String(32), nullable=False, index=True),
            sa.Column("waiver_type", sa.String(30), nullable=False),
            sa.Column("amount", sa.Integer(), nullable=False),
            sa.Column("reason", sa.Text(), nullable=False),
            sa.Column("reference_code", sa.String(64), nullable=True),
            sa.Column("approved_by_id", sa.Integer(), sa.ForeignKey("staff_users.id"), nullable=False),
            sa.Column("approved_by_email", sa.String(180), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )

    if not inspector.has_table("registrations"):
        op.create_table(
            "registrations",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("registration_id", sa.String(32), nullable=False, unique=True, index=True),
            sa.Column("category", sa.String(40), nullable=False, index=True),
            sa.Column("programme", sa.String(120), nullable=False),
            sa.Column("fee", sa.Integer(), nullable=False),
            sa.Column("full_name", sa.String(150), nullable=False),
            sa.Column("dob", sa.String(20), nullable=True),
            sa.Column("age", sa.Integer(), nullable=True),
            sa.Column("email", sa.String(180), nullable=False, index=True),
            sa.Column("mobile", sa.String(20), nullable=False, index=True),
            sa.Column("form_data", sa.Text(), nullable=False),
            sa.Column("consent_version", sa.String(20), nullable=False),
            sa.Column("consent_timestamp", sa.String(40), nullable=False),
            sa.Column("payment_status", sa.String(40), nullable=False, index=True),
            sa.Column("enrolment_status", sa.String(40), nullable=False, index=True),
            sa.Column("waiver_id", sa.Integer(), sa.ForeignKey("waivers.id"), nullable=True),
            sa.Column("created_at", sa.String(40), nullable=False),
            sa.Column("updated_at", sa.String(40), nullable=True),
        )
    else:
        reg_cols = {c["name"] for c in inspector.get_columns("registrations")}
        if "waiver_id" not in reg_cols:
            op.add_column("registrations", sa.Column("waiver_id", sa.Integer(), nullable=True))
        if "updated_at" not in reg_cols:
            op.add_column("registrations", sa.Column("updated_at", sa.String(40), nullable=True))

    if not inspector.has_table("audit_logs"):
        op.create_table(
            "audit_logs",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("actor_id", sa.Integer(), sa.ForeignKey("staff_users.id"), nullable=True),
            sa.Column("actor_email", sa.String(180), nullable=False),
            sa.Column("actor_role", sa.String(50), nullable=False),
            sa.Column("action", sa.String(60), nullable=False, index=True),
            sa.Column("record_type", sa.String(40), nullable=False),
            sa.Column("record_id", sa.String(64), nullable=True, index=True),
            sa.Column("old_value", sa.Text(), nullable=True),
            sa.Column("new_value", sa.Text(), nullable=True),
            sa.Column("reason", sa.Text(), nullable=True),
            sa.Column("ip_address", sa.String(64), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, index=True),
        )

    if not inspector.has_table("payment_orders"):
        op.create_table(
            "payment_orders",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("registration_id", sa.String(32), nullable=False, index=True),
            sa.Column("provider", sa.String(30), nullable=False),
            sa.Column("gateway_order_id", sa.String(120), nullable=False, unique=True, index=True),
            sa.Column("gateway_payment_id", sa.String(120), nullable=True, unique=True),
            sa.Column("amount_paise", sa.Integer(), nullable=False),
            sa.Column("currency", sa.String(10), nullable=False),
            sa.Column("status", sa.String(30), nullable=False),
            sa.Column("raw_payload", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )

    if not inspector.has_table("webhook_events"):
        op.create_table(
            "webhook_events",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("provider", sa.String(30), nullable=False),
            sa.Column("event_id", sa.String(160), nullable=False, unique=True, index=True),
            sa.Column("event_type", sa.String(80), nullable=False),
            sa.Column("payload_hash", sa.String(64), nullable=False),
            sa.Column("status", sa.String(30), nullable=False),
            sa.Column("processed_at", sa.DateTime(timezone=True), nullable=False),
        )

    if not inspector.has_table("rate_limit_hits"):
        op.create_table(
            "rate_limit_hits",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("bucket_key", sa.String(160), nullable=False, index=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, index=True),
        )


def downgrade() -> None:
    op.drop_table("rate_limit_hits")
    op.drop_table("webhook_events")
    op.drop_table("payment_orders")
    op.drop_table("audit_logs")
    op.drop_table("registrations")
    op.drop_table("waivers")
    op.drop_table("staff_users")
    op.drop_table("registration_sequences")
    op.drop_table("programmes")
