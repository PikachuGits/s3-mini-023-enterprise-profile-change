"""Create the local CRM adapter profile, change request, and outbox tables.

Revision ID: 0001_enterprise_change_requests
Revises:
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0001_enterprise_change_requests"
down_revision = None
branch_labels = None
depends_on = None


def _uuid_type():
    return sa.Uuid(as_uuid=True)


def _json_type():
    return sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    op.create_table(
        "enterprise_profiles",
        sa.Column("short_name", sa.String(), nullable=False),
        sa.Column("logo_url", sa.Text(), nullable=True),
        sa.Column("intro", sa.Text(), server_default="", nullable=False),
        sa.Column("industry_tags", _json_type(), nullable=False),
        sa.Column("offer_tags", _json_type(), nullable=False),
        sa.Column("need_tags", _json_type(), nullable=False),
        sa.Column("employee_scale", sa.String(), nullable=False),
        sa.Column("employee_scale_options", _json_type(), nullable=False),
        sa.Column("street_code", sa.String(), nullable=False),
        sa.Column("legal_name", sa.String(), server_default="", nullable=False),
        sa.Column("unified_social_credit_code", sa.String(), server_default="", nullable=False),
        sa.Column("member_level", sa.String(), server_default="", nullable=False),
        sa.Column("id", _uuid_type(), primary_key=True),
        sa.Column("org_id", _uuid_type(), nullable=False),
        sa.Column("site_id", _uuid_type(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("created_by", _uuid_type(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("length(intro) <= 500", name="ck_enterprise_profile_intro_max_500"),
    )
    op.create_index("ix_enterprise_profiles_org_id", "enterprise_profiles", ["org_id"])
    op.create_index("ix_enterprise_profiles_site_id", "enterprise_profiles", ["site_id"])

    op.create_table(
        "enterprise_change_requests",
        sa.Column("enterprise_id", _uuid_type(), nullable=False),
        sa.Column("submitted_by", _uuid_type(), nullable=False),
        sa.Column("diff", _json_type(), nullable=False),
        sa.Column("status", sa.String(length=32), server_default="pending", nullable=False),
        sa.Column("reviewed_by", _uuid_type(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reject_reason", sa.Text(), nullable=True),
        sa.Column("id", _uuid_type(), primary_key=True),
        sa.Column("org_id", _uuid_type(), nullable=False),
        sa.Column("site_id", _uuid_type(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("created_by", _uuid_type(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'partially_approved', 'rejected', 'cancelled')",
            name="ck_enterprise_change_requests_status",
        ),
    )
    op.create_index("ix_enterprise_change_requests_org_id", "enterprise_change_requests", ["org_id"])
    op.create_index("ix_enterprise_change_requests_site_id", "enterprise_change_requests", ["site_id"])
    op.create_index(
        "uq_enterprise_change_requests_one_pending",
        "enterprise_change_requests",
        ["org_id", "enterprise_id"],
        unique=True,
        postgresql_where=sa.text("status = 'pending' AND deleted_at IS NULL"),
        sqlite_where=sa.text("status = 'pending' AND deleted_at IS NULL"),
    )
    op.create_index(
        "ix_enterprise_change_requests_current",
        "enterprise_change_requests",
        ["org_id", "site_id", "enterprise_id", "created_at"],
    )

    op.create_table(
        "outbox_events",
        sa.Column("id", _uuid_type(), primary_key=True),
        sa.Column("org_id", _uuid_type(), nullable=False),
        sa.Column("site_id", _uuid_type(), nullable=False),
        sa.Column("event_type", sa.String(length=128), nullable=False),
        sa.Column("aggregate_id", _uuid_type(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=200), nullable=False),
        sa.Column("payload", _json_type(), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="pending", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "status IN ('pending', 'sending', 'sent', 'failed')",
            name="ck_outbox_events_status",
        ),
    )
    op.create_index("uq_outbox_events_idempotency_key", "outbox_events", ["idempotency_key"], unique=True)
    op.create_index("ix_outbox_events_pending_created", "outbox_events", ["status", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_outbox_events_pending_created", table_name="outbox_events")
    op.drop_index("uq_outbox_events_idempotency_key", table_name="outbox_events")
    op.drop_table("outbox_events")

    op.drop_index("ix_enterprise_change_requests_current", table_name="enterprise_change_requests")
    op.drop_index("uq_enterprise_change_requests_one_pending", table_name="enterprise_change_requests")
    op.drop_index("ix_enterprise_change_requests_site_id", table_name="enterprise_change_requests")
    op.drop_index("ix_enterprise_change_requests_org_id", table_name="enterprise_change_requests")
    op.drop_table("enterprise_change_requests")

    op.drop_index("ix_enterprise_profiles_site_id", table_name="enterprise_profiles")
    op.drop_index("ix_enterprise_profiles_org_id", table_name="enterprise_profiles")
    op.drop_table("enterprise_profiles")
