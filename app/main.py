from __future__ import annotations

from fastapi import FastAPI
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.api import router
from app.db import build_engine, build_session_factory


def create_app(
    database_url: str | None = None,
    *,
    engine: Engine | None = None,
    session_factory: sessionmaker[Session] | None = None,
) -> FastAPI:
    app = FastAPI(title="Enterprise Change Request API", version="1.0.0")
    active_engine = engine
    if session_factory is None:
        active_engine = active_engine or build_engine(database_url)
        session_factory = build_session_factory(active_engine)
    app.state.engine = active_engine
    app.state.session_factory = session_factory
    app.include_router(router)
    return app


app = create_app()
