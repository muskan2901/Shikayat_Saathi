import os
import tempfile

# Must run before importing the app: keep tests away from the real database and seed data.
os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/lifespan.db"
os.environ["SEED_ON_STARTUP"] = "false"
os.environ["ADMIN_PIN"] = "1234"
# National console: fixed test secrets, no background scheduler, nothing written into backend/data/.
os.environ["PHONE_ENCRYPTION_KEY"] = "dGVzdC1waG9uZS1rZXktMzItYnl0ZXMtbG9uZy0hISE="
os.environ["SHIKAYAT_VOICE_API_KEY"] = "test-voice-key"
os.environ["VOICE_WEBHOOK_SECRET"] = "test-webhook-secret"
os.environ["FOLLOWUP_SCHEDULER_ENABLED"] = "false"
os.environ["SEED_DEMO_COMPLAINTS"] = "false"
os.environ["DEMO_ACCOUNTS_FILE"] = f"{tempfile.mkdtemp()}/.demo_accounts"
for _name in ("VOICE_API_KEY", "VOICE_FROM_NUMBER", "VOICE_OFFICER_CONNECT_AGENT_ID",
              "VOICE_OFFICER_FOLLOWUP_AGENT_ID", "VOICE_CITIZEN_UPDATE_AGENT_ID"):
    os.environ.pop(_name, None)

# Never read a developer's .env (it holds real voice platform keys and agent ids): tests must see only the values above.
from app.config import Settings  # noqa: E402

Settings.model_config["env_file"] = None

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402
from sqlmodel import Session, create_engine  # noqa: E402

from argon2 import PasswordHasher  # noqa: E402

import app.auth as auth_module  # noqa: E402
from app.db import get_session, init_db  # noqa: E402
from app.demo_accounts import seed_demo_accounts  # noqa: E402
from app.main import app  # noqa: E402
from app.seed.national import seed_reference  # noqa: E402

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


@pytest.fixture()
def nat(engine, client, monkeypatch):
    """Client on a DB with geography, departments, offices and demo accounts seeded (fast password hashing)."""
    monkeypatch.setattr(auth_module, "_hasher", PasswordHasher(time_cost=1, memory_cost=1024, parallelism=1))
    with Session(engine) as s:
        seed_reference(s)
        seed_demo_accounts(s)
    return client
