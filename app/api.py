from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Request
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_session
from app.errors import ContractError
from app.iam import Principal, get_principal
from app.models import EnterpriseChangeRequest, EnterpriseProfile, OutboxEvent
from app.schemas import (
    ChangeRequestCreate,
    ChangeRequestRead,
    CurrentChangeRequestRead,
    EnterpriseProfileRead,
)
from app.validation import validate_text_values


router = APIRouter()
EDITABLE_FIELDS = frozenset(
    {
        "short_name",
        "logo_url",
        "intro",
        "industry_tags",
        "offer_tags",
        "need_tags",
        "employee_scale",
        "street_code",
    }
)
NON_EDITABLE_FIELDS = frozenset({"legal_name", "unified_social_credit_code", "member_level"})
NON_NULLABLE_FIELDS = EDITABLE_FIELDS - {"logo_url"}


def _profile_for(principal: Principal, session: Session) -> EnterpriseProfile:
    stmt = select(EnterpriseProfile).where(
        EnterpriseProfile.id == principal.enterprise_id,
        EnterpriseProfile.org_id == principal.org_id,
        EnterpriseProfile.site_id == principal.site_id,
        EnterpriseProfile.deleted_at.is_(None),
    )
    profile = session.scalar(stmt)
    if profile is None:
        raise ContractError(404, "ENTERPRISE_NOT_FOUND", "Enterprise profile was not found.")
    return profile


def _request_query(principal: Principal, session: Session):
    return select(EnterpriseChangeRequest).where(
        EnterpriseChangeRequest.enterprise_id == principal.enterprise_id,
        EnterpriseChangeRequest.org_id == principal.org_id,
        EnterpriseChangeRequest.site_id == principal.site_id,
        EnterpriseChangeRequest.deleted_at.is_(None),
    )


@router.get("/api/mini/me/enterprise", response_model=EnterpriseProfileRead)
def get_my_enterprise(
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> EnterpriseProfileRead:
    return EnterpriseProfileRead.model_validate(_profile_for(principal, session))


@router.post(
    "/api/mini/me/enterprise/change-requests",
    response_model=ChangeRequestRead,
    status_code=201,
)
async def submit_change_request(
    request: Request,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> ChangeRequestRead:
    try:
        raw: Any = await request.json()
    except Exception as exc:
        raise ContractError(422, "INVALID_JSON", "Request body must be valid JSON.") from exc
    if not isinstance(raw, dict):
        raise ContractError(422, "INVALID_BODY", "Request body must be a JSON object.")

    forbidden = sorted(NON_EDITABLE_FIELDS.intersection(raw))
    if forbidden:
        raise ContractError(
            422,
            "FIELD_NOT_EDITABLE",
            "One or more submitted fields cannot be changed from the member mini-program.",
            errors=[{"field": field} for field in forbidden],
        )

    try:
        payload = ChangeRequestCreate.model_validate(raw)
    except ValidationError as exc:
        raise ContractError(
            422,
            "INVALID_REQUEST",
            "Request contains unknown fields or values outside the API contract.",
            errors=[
                {"field": ".".join(str(part) for part in error["loc"]), "type": error["type"]}
                for error in exc.errors()
            ],
        ) from exc

    profile = _profile_for(principal, session)
    pending_stmt = _request_query(principal, session).where(
        EnterpriseChangeRequest.status == "pending"
    )
    if session.scalar(pending_stmt.limit(1)) is not None:
        raise ContractError(409, "PENDING_REQUEST_EXISTS", "A pending request already exists for this enterprise.")

    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise ContractError(422, "NO_CHANGES", "No editable fields were provided.")

    for field, value in changes.items():
        if field not in EDITABLE_FIELDS:
            raise ContractError(422, "INVALID_FIELD", f"Field '{field}' is not editable.")
        if value is None and field in NON_NULLABLE_FIELDS:
            raise ContractError(422, "INVALID_VALUE", f"Field '{field}' cannot be null.")
        if field == "employee_scale" and value is not None:
            options = set(profile.employee_scale_options or [profile.employee_scale])
            if value not in options:
                raise ContractError(422, "INVALID_ENUM", "employee_scale must match the S2-CRM enum catalog.")
        if value is not None:
            validate_text_values(field, value)

    diff: list[dict[str, Any]] = []
    unordered_tag_fields = {"industry_tags", "offer_tags", "need_tags"}
    for field, new_value in changes.items():
        old_value = getattr(profile, field)
        if field in unordered_tag_fields and old_value is not None and new_value is not None:
            unchanged = set(old_value) == set(new_value)
        else:
            unchanged = old_value == new_value
        if not unchanged:
            diff.append({"field": field, "old_value": old_value, "new_value": new_value})
    if not diff:
        raise ContractError(422, "NO_CHANGES", "The submitted values match the current enterprise profile.")

    request_id = uuid4()
    change_request = EnterpriseChangeRequest(
        id=request_id,
        org_id=principal.org_id,
        site_id=principal.site_id,
        enterprise_id=principal.enterprise_id,
        submitted_by=principal.user_id,
        created_by=principal.user_id,
        diff=diff,
        status="pending",
    )
    outbox = OutboxEvent(
        org_id=principal.org_id,
        site_id=principal.site_id,
        event_type="enterprise_change.submitted",
        aggregate_id=request_id,
        idempotency_key=f"enterprise-change-submitted:{request_id}",
        payload={
            "change_request_id": str(request_id),
            "enterprise_id": str(principal.enterprise_id),
            "submitted_by": str(principal.user_id),
            "diff": diff,
        },
        status="pending",
    )
    session.add_all([change_request, outbox])
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        # The partial unique index is the race-safe guard if concurrent requests pass the read check.
        pending = session.scalar(pending_stmt.limit(1))
        if pending is not None:
            raise ContractError(
                409,
                "PENDING_REQUEST_EXISTS",
                "A pending request already exists for this enterprise.",
            ) from exc
        raise
    session.refresh(change_request)
    return ChangeRequestRead(
        id=change_request.id,
        status=change_request.status,
        diff=change_request.diff,
        created_at=change_request.created_at,
    )


@router.get(
    "/api/mini/me/enterprise/change-requests/current",
    response_model=CurrentChangeRequestRead,
)
def get_current_change_request(
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> CurrentChangeRequestRead:
    _profile_for(principal, session)
    stmt = _request_query(principal, session).order_by(
        EnterpriseChangeRequest.created_at.desc(), EnterpriseChangeRequest.id.desc()
    )
    current = session.scalar(stmt.limit(1))
    if current is None:
        return CurrentChangeRequestRead()
    return CurrentChangeRequestRead(
        id=current.id,
        status=current.status,
        reject_reason=current.reject_reason,
        created_at=current.created_at,
        reviewed_at=current.reviewed_at,
    )


@router.post(
    "/api/mini/me/enterprise/change-requests/{request_id}/cancel",
    response_model=CurrentChangeRequestRead,
)
def cancel_change_request(
    request_id: UUID,
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
) -> CurrentChangeRequestRead:
    _profile_for(principal, session)
    stmt = _request_query(principal, session).where(EnterpriseChangeRequest.id == request_id)
    change_request = session.scalar(stmt.limit(1))
    if change_request is None:
        raise ContractError(404, "CHANGE_REQUEST_NOT_FOUND", "Change request was not found.")
    if change_request.status != "pending":
        raise ContractError(409, "REQUEST_NOT_PENDING", "Only a pending change request can be cancelled.")

    cancelled_at = datetime.now(timezone.utc)
    result = session.execute(
        update(EnterpriseChangeRequest)
        .where(
            EnterpriseChangeRequest.id == request_id,
            EnterpriseChangeRequest.enterprise_id == principal.enterprise_id,
            EnterpriseChangeRequest.org_id == principal.org_id,
            EnterpriseChangeRequest.site_id == principal.site_id,
            EnterpriseChangeRequest.status == "pending",
            EnterpriseChangeRequest.deleted_at.is_(None),
        )
        .values(status="cancelled", updated_at=cancelled_at)
    )
    if result.rowcount != 1:
        session.rollback()
        raise ContractError(409, "REQUEST_NOT_PENDING", "Only a pending change request can be cancelled.")
    session.commit()
    return CurrentChangeRequestRead(
        id=change_request.id,
        status="cancelled",
        reject_reason=change_request.reject_reason,
        created_at=change_request.created_at,
        reviewed_at=change_request.reviewed_at,
    )
