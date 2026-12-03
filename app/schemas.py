from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class EnterpriseProfileRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    short_name: str
    logo_url: str | None
    intro: str
    industry_tags: list[str]
    offer_tags: list[str]
    need_tags: list[str]
    employee_scale: str
    street_code: str


class ChangeRequestCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    short_name: str | None = None
    logo_url: str | None = None
    intro: str | None = Field(default=None, max_length=500)
    industry_tags: list[str] | None = Field(default=None, max_length=5)
    offer_tags: list[str] | None = Field(default=None, max_length=8)
    need_tags: list[str] | None = Field(default=None, max_length=8)
    employee_scale: str | None = None
    street_code: str | None = None


class ChangeRequestRead(BaseModel):
    id: UUID
    status: str
    diff: list[dict[str, Any]]
    created_at: datetime


class CurrentChangeRequestRead(BaseModel):
    id: UUID | None = None
    status: str | None = None
    reject_reason: str | None = None
    created_at: datetime | None = None
    reviewed_at: datetime | None = None
