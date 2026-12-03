from __future__ import annotations

import sys
from pathlib import Path
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from app.db import get_session  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import Base, EnterpriseProfile  # noqa: E402

ORG_ID = UUID("a0000000-0000-4000-8000-000000000001")
SITE_ID = UUID("a0000000-0000-4000-8000-000000000002")
ENTERPRISE_ID = UUID("a0000000-0000-4000-8000-000000000003")
USER_ID = UUID("a0000000-0000-4000-8000-000000000004")


@pytest.fixture()
def engine():
    db_engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(db_engine)
    yield db_engine
    db_engine.dispose()


@pytest.fixture()
def session_factory(engine):
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


@pytest.fixture()
def app(session_factory):
    application = create_app(session_factory=session_factory)

    def override_get_session():
        with session_factory() as session:
            yield session

    application.dependency_overrides[get_session] = override_get_session
    return application


@pytest.fixture()
def client(app):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def identity_headers():
    return {
        "X-User-Id": str(USER_ID),
        "X-Org-Id": str(ORG_ID),
        "X-Site-Id": str(SITE_ID),
        "X-Enterprise-Id": str(ENTERPRISE_ID),
        "X-Role": "enterprise_admin",
    }


@pytest.fixture()
def profile(session_factory):
    with session_factory() as session:
        row = EnterpriseProfile(
            id=ENTERPRISE_ID,
            org_id=ORG_ID,
            site_id=SITE_ID,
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
        session.add(row)
        session.commit()
        session.refresh(row)
        return row
