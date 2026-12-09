"""Phase 3 schema additions: batches, notes, refund requests, email templates, policy settings, programme versioning.

Revision ID: 0003_phase3_admin_dashboards
Revises: 0002_phase2_public_experience
Create Date: 2026-12-09
"""

from alembic import op
import sqlalchemy as sa

revision = "0003_phase3_admin_dashboards"
down_revision = "0002_phase2_public_experience"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if not inspector.has_table("batches"):
        op.create_table(
            "batches",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("code", sa.String(40), nullable=False, unique=True, index=True),
            sa.Column("name", sa.String(120), nullable=False),
            sa.Column("programme", sa.String(120), nullable=False),
            sa.Column("category", sa.String(40), nullable=False, server_default="all"),
            sa.Column("mode", sa.String(80), nullable=False),
            sa.Column("start_date", sa.String(20), nullable=False),
            sa.Column("end_date", sa.String(20), nullable=False),
            sa.Column("capacity", sa.Integer(), nullable=False, server_default="30"),
            sa.Column("auto_promote_waitlist", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )

    if inspector.has_table("programmes"):
        cols = {c["name"] for c in inspector.get_columns("programmes")}
        for col_name, col_def in [
            ("gst_rate", sa.Column("gst_rate", sa.Float(), nullable=False, server_default="18")),
            ("gst_treatment", sa.Column("gst_treatment", sa.String(20), nullable=False, server_default="inclusive")),
            ("effective_from", sa.Column("effective_from", sa.String(20), nullable=True)),
            ("version", sa.Column("version", sa.Integer(), nullable=False, server_default="1")),
            ("updated_by_email", sa.Column("updated_by_email", sa.String(180), nullable=True)),
        ]:
            if col_name not in cols:
                op.add_column("programmes", col_def)

    if inspector.has_table("registrations"):
        cols = {c["name"] for c in inspector.get_columns("registrations")}
        if "batch_id" not in cols:
            op.add_column("registrations", sa.Column("batch_id", sa.Integer(), nullable=True))

    if inspector.has_table("payment_orders"):
        cols = {c["name"] for c in inspector.get_columns("payment_orders")}
        if "reconciled" not in cols:
            op.add_column("payment_orders", sa.Column("reconciled", sa.Boolean(), nullable=False, server_default=sa.false()))
        if "settlement_status" not in cols:
            op.add_column("payment_orders", sa.Column("settlement_status", sa.String(30), nullable=False, server_default="Pending"))

    if not inspector.has_table("registration_notes"):
        op.create_table(
            "registration_notes",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("registration_id", sa.String(32), nullable=False, index=True),
            sa.Column("author_id", sa.Integer(), sa.ForeignKey("staff_users.id"), nullable=True),
            sa.Column("author_email", sa.String(180), nullable=False),
            sa.Column("author_role", sa.String(50), nullable=False),
            sa.Column("note", sa.Text(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )

    if not inspector.has_table("refund_requests"):
        op.create_table(
            "refund_requests",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("registration_id", sa.String(32), nullable=False, index=True),
            sa.Column("payment_order_id", sa.Integer(), sa.ForeignKey("payment_orders.id"), nullable=True),
            sa.Column("amount", sa.Integer(), nullable=False),
            sa.Column("refund_type", sa.String(20), nullable=False),
            sa.Column("reason", sa.Text(), nullable=False),
            sa.Column("status", sa.String(30), nullable=False, server_default="Requested"),
            sa.Column("requested_by_email", sa.String(180), nullable=False),
            sa.Column("approved_by_email", sa.String(180), nullable=True),
            sa.Column("gateway_refund_id", sa.String(120), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )

    if not inspector.has_table("email_templates"):
        op.create_table(
            "email_templates",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("template_key", sa.String(60), nullable=False, unique=True, index=True),
            sa.Column("subject_template", sa.String(200), nullable=False),
            sa.Column("body_intro", sa.Text(), nullable=False),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("updated_by_email", sa.String(180), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )

    if not inspector.has_table("policy_settings"):
        op.create_table(
            "policy_settings",
            sa.Column("key", sa.String(60), primary_key=True),
            sa.Column("value", sa.Text(), nullable=False),
            sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("updated_by_email", sa.String(180), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )


def downgrade() -> None:
    op.drop_table("policy_settings")
    op.drop_table("email_templates")
    op.drop_table("refund_requests")
    op.drop_table("registration_notes")
    op.drop_table("batches")
