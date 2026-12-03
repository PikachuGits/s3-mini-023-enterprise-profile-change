from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Index,
    JSON,
    String,
    Text,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


JSON_TYPE = JSON().with_variant(JSONB(), "postgresql")


class Base(DeclarativeBase):
    pass


class TenantAuditMixin:
    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    org_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)
    site_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    created_by: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class EnterpriseProfile(Base, TenantAuditMixin):
    """Minimal local adapter fixture for the upstream S2-CRM enterprise profile."""

    __tablename__ = "enterprise_profiles"
    __table_args__ = (
        CheckConstraint("length(intro) <= 500", name="ck_enterprise_profile_intro_max_500"),
    )

    short_name: Mapped[str] = mapped_column(String, nullable=False)
    logo_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    intro: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    industry_tags: Mapped[list[str]] = mapped_column(JSON_TYPE, nullable=False, default=list)
    offer_tags: Mapped[list[str]] = mapped_column(JSON_TYPE, nullable=False, default=list)
    need_tags: Mapped[list[str]] = mapped_column(JSON_TYPE, nullable=False, default=list)
    employee_scale: Mapped[str] = mapped_column(String, nullable=False)
    # This catalog is supplied by the CRM adapter. Values in tests are synthetic, not project enums.
    employee_scale_options: Mapped[list[str]] = mapped_column(JSON_TYPE, nullable=False, default=list)
    street_code: Mapped[str] = mapped_column(String, nullable=False)

    # Non-editable fields are held by the upstream profile but are never exposed by the API.
    legal_name: Mapped[str] = mapped_column(String, nullable=False, default="", server_default="")
    unified_social_credit_code: Mapped[str] = mapped_column(
        String, nullable=False, default="", server_default=""
    )
    member_level: Mapped[str] = mapped_column(String, nullable=False, default="", server_default="")


class EnterpriseChangeRequest(Base, TenantAuditMixin):
    __tablename__ = "enterprise_change_requests"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'approved', 'partially_approved', 'rejected', 'cancelled')",
            name="ck_enterprise_change_requests_status",
        ),
        Index(
            "uq_enterprise_change_requests_one_pending",
            "org_id",
            "enterprise_id",
            unique=True,
            postgresql_where=text("status = 'pending' AND deleted_at IS NULL"),
            sqlite_where=text("status = 'pending' AND deleted_at IS NULL"),
        ),
        Index(
            "ix_enterprise_change_requests_current",
            "org_id",
            "site_id",
            "enterprise_id",
            "created_at",
        ),
    )

    # enterprise_id is resolved through the S2-CRM adapter; no local cross-service FK is assumed.
    enterprise_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    submitted_by: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    diff: Mapped[list[dict[str, Any]]] = mapped_column(JSON_TYPE, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    reviewed_by: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reject_reason: Mapped[str | None] = mapped_column(Text, nullable=True)


class OutboxEvent(Base):
    __tablename__ = "outbox_events"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'sending', 'sent', 'failed')",
            name="ck_outbox_events_status",
        ),
        Index("uq_outbox_events_idempotency_key", "idempotency_key", unique=True),
        Index("ix_outbox_events_pending_created", "status", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    org_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    site_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    event_type: Mapped[str] = mapped_column(String(128), nullable=False)
    aggregate_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(200), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON_TYPE, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
