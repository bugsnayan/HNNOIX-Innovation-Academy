"""Add contact_messages table for public Contact Us submissions.

Revision ID: 0004_contact_messages
Revises: 0003_phase3_admin_dashboards
Create Date: 2026-12-12 00:00:00
"""

from alembic import op
import sqlalchemy as sa


revision = "0004_contact_messages"
down_revision = "0003_phase3_admin_dashboards"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("contact_messages"):
        op.create_table(
            "contact_messages",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("reference_code", sa.String(length=24), nullable=False),
            sa.Column("full_name", sa.String(length=140), nullable=False),
            sa.Column("email", sa.String(length=180), nullable=False),
            sa.Column("phone", sa.String(length=30), nullable=True),
            sa.Column("organisation", sa.String(length=180), nullable=True),
            sa.Column("interest", sa.String(length=80), nullable=False),
            sa.Column("message", sa.Text(), nullable=False),
            sa.Column("routed_to", sa.String(length=180), nullable=False),
            sa.Column("consent_given", sa.Boolean(), nullable=False, server_default=sa.text("1")),
            sa.Column(
                "email_delivery_status",
                sa.String(length=40),
                nullable=False,
                server_default="pending",
            ),
            sa.Column("status", sa.String(length=30), nullable=False, server_default="New"),
            sa.Column("admin_notes", sa.Text(), nullable=True),
            sa.Column("ip_address", sa.String(length=64), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_contact_messages_reference_code", "contact_messages", ["reference_code"], unique=True)
        op.create_index("ix_contact_messages_email", "contact_messages", ["email"])
        op.create_index("ix_contact_messages_interest", "contact_messages", ["interest"])
        op.create_index("ix_contact_messages_status", "contact_messages", ["status"])
        op.create_index("ix_contact_messages_created_at", "contact_messages", ["created_at"])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if inspector.has_table("contact_messages"):
        op.drop_table("contact_messages")
