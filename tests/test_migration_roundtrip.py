from __future__ import annotations

import sys
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect
from sqlalchemy.pool import StaticPool

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))


def test_alembic_upgrade_and_downgrade_roundtrip():
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    config = Config(str(BASE_DIR / "alembic.ini"))
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
        upgraded_tables = set(inspect(connection).get_table_names())
        assert {
            "enterprise_profiles",
            "enterprise_change_requests",
            "outbox_events",
            "alembic_version",
        }.issubset(upgraded_tables)

        command.downgrade(config, "-1")
        downgraded_tables = set(inspect(connection).get_table_names())
        assert "enterprise_change_requests" not in downgraded_tables
        assert "enterprise_profiles" not in downgraded_tables
        assert "outbox_events" not in downgraded_tables
        assert "alembic_version" in downgraded_tables
    engine.dispose()
