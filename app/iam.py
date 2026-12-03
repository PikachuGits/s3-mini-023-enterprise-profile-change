from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from fastapi import Header

from app.errors import ContractError


@dataclass(frozen=True, slots=True)
class Principal:
    user_id: UUID
    org_id: UUID
    site_id: UUID
    enterprise_id: UUID
    role: str


def get_principal(
    x_user_id: UUID | None = Header(default=None, alias="X-User-Id"),
    x_org_id: UUID | None = Header(default=None, alias="X-Org-Id"),
    x_site_id: UUID | None = Header(default=None, alias="X-Site-Id"),
    x_enterprise_id: UUID | None = Header(default=None, alias="X-Enterprise-Id"),
    x_role: str | None = Header(default=None, alias="X-Role"),
) -> Principal:
    """Trusted identity adapter seam; production must populate these claims from verified auth."""
    if not all((x_user_id, x_org_id, x_site_id, x_enterprise_id, x_role)):
        raise ContractError(401, "AUTH_REQUIRED", "Authenticated enterprise identity is required.")
    if x_role.strip().lower() != "enterprise_admin":
        raise ContractError(403, "FORBIDDEN", "Only an authenticated enterprise administrator may use this API.")
    return Principal(
        user_id=x_user_id,
        org_id=x_org_id,
        site_id=x_site_id,
        enterprise_id=x_enterprise_id,
        role=x_role.strip().lower(),
    )
