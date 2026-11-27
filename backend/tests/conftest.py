import os
import tempfile

# Must run before importing the app: keep tests away from the real database and seed data.
os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/lifespan.db"
os.environ["SEED_ON_STARTUP"] = "false"
os.environ["ADMIN_PIN"] = "1234"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402
from sqlmodel import Session, create_engine  # noqa: E402

from app.db import get_session, init_db  # noqa: E402
from app.main import app  # noqa: E402

ADMIN = {"X-Admin-Pin": "1234"}


@pytest.fixture()
def engine():
    """Isolated in-memory SQLite database per test."""
    eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    init_db(eng)
    yield eng
    eng.dispose()


@pytest.fixture()
def session(engine):
    with Session(engine) as s:
        yield s


@pytest.fixture()
def client(engine):
    def _session_override():
        with Session(engine) as s:
            yield s

    app.dependency_overrides[get_session] = _session_override
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture()
def admin():
    return dict(ADMIN)


def complaint_payload(**overrides):
    body = {
        "category": "municipal",
        "subcategory": "streetlight",
        "description": "Meri gali ki light ek mahine se band hai.",
        "citizen_name": "Sunita Verma",
        "location": "Vijay Nagar, Indore",
        "ward": "Ward 37",
        "language": "hinglish",
    }
    body.update(overrides)
    return body


@pytest.fixture()
def make_complaint(client):
    def _make(**overrides):
        res = client.post("/api/complaints", json=complaint_payload(**overrides))
        assert res.status_code == 201, res.text
        return res.json()

    return _make
