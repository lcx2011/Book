"""Shared fixtures for the test suite.

webview is a GUI library that can't be imported in headless CI — stub it out
before any backend module is imported so that `backend.main` doesn't crash.
"""

import sys
from unittest.mock import MagicMock

# Stub out GUI/display libraries before importing backend modules.
sys.modules.setdefault("webview", MagicMock())

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool


@pytest.fixture
def test_engine():
    """One shared in-memory SQLite engine for the whole test session.

    StaticPool is required: each new connection to sqlite:///:memory: gets an
    empty database, so without it the schema created by create_all disappears
    the moment a second connection is opened.
    """
    eng = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(eng, "connect")
    def _set_pragmas(dbapi_conn, _):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    from backend.db import Base
    from backend import models  # noqa – registers ORM classes on Base

    Base.metadata.create_all(bind=eng)
    yield eng
    eng.dispose()


@pytest.fixture
def db(test_engine):
    """Fresh transactional session per test; rolls back after each test."""
    Session = sessionmaker(bind=test_engine, autoflush=False, autocommit=False)
    sess = Session()
    yield sess
    sess.rollback()
    sess.close()


@pytest.fixture
def client(db):
    """TestClient with the DB dependency overridden to use the test session."""
    from backend.main import app
    from backend.db import get_session

    def _override():
        yield db

    app.dependency_overrides[get_session] = _override
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c
    app.dependency_overrides.clear()
