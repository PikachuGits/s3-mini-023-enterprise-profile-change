from __future__ import annotations

from uuid import UUID

import pytest
from sqlalchemy import select

from app.models import EnterpriseChangeRequest, EnterpriseProfile, OutboxEvent
from tests.conftest import ENTERPRISE_ID, ORG_ID, SITE_ID, USER_ID

BASE = "/api/mini/me/enterprise"


def seed_profile(session_factory, *, enterprise_id=ENTERPRISE_ID, org_id=ORG_ID, site_id=SITE_ID):
    with session_factory() as session:
        profile = EnterpriseProfile(
            id=enterprise_id,
            org_id=org_id,
            site_id=site_id,
            created_by=USER_ID,
            short_name="示例企业",
            logo_url=None,
            intro="虚构的企业简介",
            industry_tags=["科技", "教育"],
            offer_tags=["虚构资源甲"],
            need_tags=["虚构需求甲"],
            employee_scale="small",
            employee_scale_options=["small", "medium", "large"],
            street_code="SYNTH-001",
            legal_name="虚构企业全称",
            unified_social_credit_code="SYNTHETIC-CODE",
            member_level="standard",
        )
        session.add(profile)
        session.commit()


def test_get_enterprise_returns_only_member_profile_fields(client, identity_headers, profile):
    response = client.get(BASE, headers=identity_headers)
    assert response.status_code == 200
    assert response.json() == {
        "short_name": "示例企业",
        "logo_url": None,
        "intro": "虚构的企业简介",
        "industry_tags": ["科技", "教育"],
        "offer_tags": ["虚构资源甲"],
        "need_tags": ["虚构需求甲"],
        "employee_scale": "small",
        "street_code": "SYNTH-001",
    }


def test_submit_generates_server_side_diff_and_outbox(client, identity_headers, profile, session_factory):
    response = client.post(
        f"{BASE}/change-requests",
        headers=identity_headers,
        json={
            "short_name": "示例企业新称",
            "intro": "虚构的企业简介",
            "industry_tags": ["教育", "科技"],
            "offer_tags": ["虚构资源乙"],
        },
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "pending"
    assert {row["field"] for row in body["diff"]} == {"short_name", "offer_tags"}
    assert all(set(row) == {"field", "old_value", "new_value"} for row in body["diff"])
    by_field = {row["field"]: row for row in body["diff"]}
    assert by_field["short_name"] == {
        "field": "short_name",
        "old_value": "示例企业",
        "new_value": "示例企业新称",
    }
    assert by_field["offer_tags"]["old_value"] == ["虚构资源甲"]
    assert by_field["offer_tags"]["new_value"] == ["虚构资源乙"]

    with session_factory() as session:
        request_row = session.get(EnterpriseChangeRequest, UUID(body["id"]))
        outbox = session.scalar(select(OutboxEvent).where(OutboxEvent.aggregate_id == request_row.id))
        assert request_row.enterprise_id == profile.id
        assert request_row.submitted_by == USER_ID
        assert outbox.event_type == "enterprise_change.submitted"
        assert outbox.payload["change_request_id"] == body["id"]


def test_no_change_values_return_422_no_changes(client, identity_headers, profile):
    response = client.post(
        f"{BASE}/change-requests",
        headers=identity_headers,
        json={"short_name": "示例企业", "industry_tags": ["教育", "科技"]},
    )
    assert response.status_code == 422
    assert response.json()["detail"]["error_code"] == "NO_CHANGES"


def test_empty_change_object_returns_422_no_changes(client, identity_headers, profile):
    response = client.post(f"{BASE}/change-requests", headers=identity_headers, json={})
    assert response.status_code == 422
    assert response.json()["detail"]["error_code"] == "NO_CHANGES"


def test_second_pending_request_returns_409(client, identity_headers, profile):
    first = client.post(f"{BASE}/change-requests", headers=identity_headers, json={"short_name": "新称"})
    assert first.status_code == 201
    second = client.post(f"{BASE}/change-requests", headers=identity_headers, json={"intro": "另一段简介"})
    assert second.status_code == 409
    assert second.json()["detail"]["error_code"] == "PENDING_REQUEST_EXISTS"


def test_cancel_pending_request_and_allow_next_submission(client, identity_headers, profile):
    created = client.post(f"{BASE}/change-requests", headers=identity_headers, json={"short_name": "新称"})
    assert created.status_code == 201
    request_id = created.json()["id"]

    cancelled = client.post(
        f"{BASE}/change-requests/{request_id}/cancel",
        headers=identity_headers,
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"

    again = client.post(f"{BASE}/change-requests", headers=identity_headers, json={"intro": "另一段简介"})
    assert again.status_code == 201


def test_cancel_non_pending_request_returns_409(client, identity_headers, profile, session_factory):
    created = client.post(f"{BASE}/change-requests", headers=identity_headers, json={"short_name": "新称"})
    assert created.status_code == 201
    with session_factory() as session:
        row = session.get(EnterpriseChangeRequest, UUID(created.json()["id"]))
        row.status = "approved"
        session.commit()

    response = client.post(
        f"{BASE}/change-requests/{created.json()['id']}/cancel",
        headers=identity_headers,
    )
    assert response.status_code == 409
    assert response.json()["detail"]["error_code"] == "REQUEST_NOT_PENDING"


def test_current_request_returns_latest_status_and_rejection_reason(client, identity_headers, profile, session_factory):
    created = client.post(f"{BASE}/change-requests", headers=identity_headers, json={"short_name": "新称"})
    assert created.status_code == 201
    with session_factory() as session:
        row = session.get(EnterpriseChangeRequest, UUID(created.json()["id"]))
        row.status = "rejected"
        row.reject_reason = "虚构的审核原因"
        session.commit()

    response = client.get(f"{BASE}/change-requests/current", headers=identity_headers)
    assert response.status_code == 200
    assert response.json()["status"] == "rejected"
    assert response.json()["reject_reason"] == "虚构的审核原因"


@pytest.mark.parametrize("field", ["legal_name", "unified_social_credit_code", "member_level"])
def test_non_editable_fields_return_contract_422(client, identity_headers, profile, field):
    response = client.post(
        f"{BASE}/change-requests",
        headers=identity_headers,
        json={field: "不得修改"},
    )
    assert response.status_code == 422
    assert response.json()["detail"]["error_code"] == "FIELD_NOT_EDITABLE"


def test_non_enterprise_admin_is_forbidden(client, identity_headers, profile):
    headers = {**identity_headers, "X-Role": "enterprise_member"}
    response = client.post(f"{BASE}/change-requests", headers=headers, json={"short_name": "新称"})
    assert response.status_code == 403
    assert response.json()["detail"]["error_code"] == "FORBIDDEN"


def test_missing_authenticated_identity_is_unauthorized(client):
    response = client.get(BASE)
    assert response.status_code == 401
    assert response.json()["detail"]["error_code"] == "AUTH_REQUIRED"


def test_current_request_is_tenant_scoped(client, identity_headers, profile, session_factory):
    other_enterprise = UUID("a0000000-0000-4000-8000-000000000099")
    seed_profile(session_factory, enterprise_id=other_enterprise)
    other_headers = {**identity_headers, "X-Enterprise-Id": str(other_enterprise)}
    created = client.post(
        f"{BASE}/change-requests", headers=other_headers, json={"short_name": "另一示例企业"}
    )
    assert created.status_code == 201

    response = client.get(f"{BASE}/change-requests/current", headers=identity_headers)
    assert response.status_code == 200
    assert response.json()["id"] is None


def test_invalid_enum_and_size_limits_are_rejected(client, identity_headers, profile):
    bad_enum = client.post(
        f"{BASE}/change-requests", headers=identity_headers, json={"employee_scale": "unknown"}
    )
    assert bad_enum.status_code == 422
    assert bad_enum.json()["detail"]["error_code"] == "INVALID_ENUM"

    too_many_tags = client.post(
        f"{BASE}/change-requests",
        headers=identity_headers,
        json={"industry_tags": ["a", "b", "c", "d", "e", "f"]},
    )
    assert too_many_tags.status_code == 422
    assert too_many_tags.json()["detail"]["error_code"] == "INVALID_REQUEST"

    too_long_intro = client.post(
        f"{BASE}/change-requests",
        headers=identity_headers,
        json={"intro": "甲" * 501},
    )
    assert too_long_intro.status_code == 422


def test_contact_and_unsafe_markup_patterns_are_rejected(client, identity_headers, profile):
    contact = client.post(
        f"{BASE}/change-requests", headers=identity_headers, json={"intro": "电话 13800138000"}
    )
    assert contact.status_code == 422
    assert contact.json()["detail"]["error_code"] == "CONTACT_INFO_NOT_ALLOWED"

    unsafe = client.post(
        f"{BASE}/change-requests",
        headers=identity_headers,
        json={"short_name": "<script>alert(1)</script>"},
    )
    assert unsafe.status_code == 422
    assert unsafe.json()["detail"]["error_code"] == "CONTENT_REJECTED"
