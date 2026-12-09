"""Phase 2 schema additions: fee breakdown, drafts, OTPs, coupons, documents, email logs.

Revision ID: 0002_phase2_public_experience
Revises: 0001_phase1_initial
Create Date: 2026-12-09
"""

from alembic import op
import sqlalchemy as sa

revision = "0002_phase2_public_experience"
down_revision = "0001_phase1_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if inspector.has_table("registrations"):
        cols = {c["name"] for c in inspector.get_columns("registrations")}
        additions = [
            ("base_fee", sa.Column("base_fee", sa.Integer(), nullable=True)),
            ("discount_amount", sa.Column("discount_amount", sa.Integer(), nullable=False, server_default="0")),
            ("coupon_code", sa.Column("coupon_code", sa.String(40), nullable=True)),
            ("gst_rate", sa.Column("gst_rate", sa.Float(), nullable=False, server_default="18")),
            ("gst_amount", sa.Column("gst_amount", sa.Integer(), nullable=False, server_default="0")),
            ("gst_treatment", sa.Column("gst_treatment", sa.String(20), nullable=False, server_default="inclusive")),
            ("refund_policy_accepted", sa.Column("refund_policy_accepted", sa.Boolean(), nullable=False, server_default=sa.true())),
            ("receipt_number", sa.Column("receipt_number", sa.String(40), nullable=True)),
        ]
        for col_name, col_def in additions:
            if col_name not in cols:
                op.add_column("registrations", col_def)

    if not inspector.has_table("registration_drafts"):
        op.create_table(
            "registration_drafts",
            sa.Column("draft_token", sa.String(64), primary_key=True),
            sa.Column("category", sa.String(40), nullable=False, index=True),
            sa.Column("current_step", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("draft_data", sa.Text(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )

    if not inspector.has_table("otp_challenges"):
        op.create_table(
            "otp_challenges",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("purpose", sa.String(40), nullable=False, index=True),
            sa.Column("identifier", sa.String(120), nullable=False, index=True),
            sa.Column("target_contact", sa.String(180), nullable=False),
            sa.Column("otp_hash", sa.String(128), nullable=False),
            sa.Column("verified", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )

    if not inspector.has_table("coupons"):
        op.create_table(
            "coupons",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("code", sa.String(40), nullable=False, unique=True, index=True),
            sa.Column("discount_type", sa.String(20), nullable=False),
            sa.Column("discount_value", sa.Integer(), nullable=False),
            sa.Column("applicable_category", sa.String(40), nullable=False, server_default="all"),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("max_uses", sa.Integer(), nullable=True),
            sa.Column("used_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )

    if not inspector.has_table("registration_documents"):
        op.create_table(
            "registration_documents",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("registration_id", sa.String(32), nullable=False, index=True),
            sa.Column("doc_type", sa.String(40), nullable=False),
            sa.Column("original_filename", sa.String(255), nullable=False),
            sa.Column("stored_path", sa.String(500), nullable=False),
            sa.Column("mime_type", sa.String(120), nullable=False),
            sa.Column("size_bytes", sa.Integer(), nullable=False),
            sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=False),
        )

    if not inspector.has_table("email_logs"):
        op.create_table(
            "email_logs",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("registration_id", sa.String(32), nullable=False, index=True),
            sa.Column("recipient_email", sa.String(180), nullable=False),
            sa.Column("template_name", sa.String(60), nullable=False),
            sa.Column("subject", sa.String(200), nullable=False),
            sa.Column("body_preview", sa.Text(), nullable=False),
            sa.Column("provider", sa.String(40), nullable=False),
            sa.Column("status", sa.String(30), nullable=False),
            sa.Column("reminder_hour", sa.Integer(), nullable=True, index=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )


def downgrade() -> None:
    op.drop_table("email_logs")
    op.drop_table("registration_documents")
    op.drop_table("coupons")
    op.drop_table("otp_challenges")
    op.drop_table("registration_drafts")
