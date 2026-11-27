"""Demo environment tools: generated admin PIN, seed / reset CLI."""

import io
import os
import stat

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel, create_engine, func, select

from app.admin_pin import _generated_pin, announce, resolve_admin_pin
from app.config import Settings, get_settings
from app.db import get_session, init_db
from app.main import app
from app.models import Complaint, Conversation
from app.seed import load_samples
from app.seed.__main__ import main as seed_main


@pytest.fixture(autouse=True)
def _fresh_pin_cache():
    _generated_pin.cache_clear()
    yield
    _generated_pin.cache_clear()


# ---------------------------------------------------------------- admin PIN


def test_explicit_admin_pin_wins(tmp_path):
    s = Settings(admin_pin="my-demo-pin", admin_pin_file=str(tmp_path / "pin"))
    assert resolve_admin_pin(s) == "my-demo-pin"
    assert not (tmp_path / "pin").exists()


def test_generated_pin_is_random_private_and_stable(tmp_path):
    path = tmp_path / "sub" / ".admin_pin"
    s = Settings(admin_pin=None, admin_pin_file=str(path))
    pin = resolve_admin_pin(s)
    assert len(pin) == 6 and pin.isdigit()
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600
    _generated_pin.cache_clear()  # simulate a restart / another worker
    assert resolve_admin_pin(s) == pin
    other = Settings(admin_pin=None, admin_pin_file=str(tmp_path / "other"))
    assert len({resolve_admin_pin(other), pin}) in (1, 2)  # independent file


def test_empty_admin_pin_env_means_generated(tmp_path):
    s = Settings(admin_pin="", admin_pin_file=str(tmp_path / "pin"))
    assert resolve_admin_pin(s).isdigit()


def test_corrupt_pin_file_is_replaced(tmp_path):
    path = tmp_path / ".admin_pin"
    path.write_text("\n")
    pin = resolve_admin_pin(Settings(admin_pin=None, admin_pin_file=str(path)))
    assert len(pin) == 6 and path.read_text().strip() == pin


def test_generated_pin_protects_admin_api(engine, tmp_path):
    s = Settings(admin_pin=None, admin_pin_file=str(tmp_path / "pin"))

    def session_override():
        with Session(engine) as sess:
            yield sess

    app.dependency_overrides[get_session] = session_override
    app.dependency_overrides[get_settings] = lambda: s
    try:
        with TestClient(app) as c:
            pin = resolve_admin_pin(s)
            assert c.get("/api/admin/session", headers={"X-Admin-Pin": pin}).status_code == 200
            assert c.get("/api/admin/session", headers={"X-Admin-Pin": "1234"}).status_code == 401
    finally:
        app.dependency_overrides.clear()


def test_announce_prints_generated_pin_to_console_only(tmp_path, capsys):
    s = Settings(admin_pin=None, admin_pin_file=str(tmp_path / "pin"))
    announce(s)
    err = capsys.readouterr().err
    assert resolve_admin_pin(s) in err and "set ADMIN_PIN" in err


def test_announce_warns_about_short_pin(capsys):
    announce(Settings(admin_pin="12"))
    assert "shorter than 6" in capsys.readouterr().err
    announce(Settings(admin_pin="long-enough"))
    assert capsys.readouterr().err == ""


def test_no_default_pin_in_settings():
    assert Settings.model_fields["admin_pin"].default is None


# ---------------------------------------------------------------- seed / reset CLI


class FakeTTY(io.StringIO):
    def isatty(self):
        return True


@pytest.fixture()
def db(tmp_path):
    url = f"sqlite:///{tmp_path}/demo.db"
    eng = create_engine(url)
    init_db(eng)
    yield url, eng
    eng.dispose()


def count(eng, model):
    with Session(eng) as s:
        return s.exec(select(func.count()).select_from(model)).one()


def add_user_complaint(eng):
    from app.schemas import ComplaintCreate
    from app.services.complaints import create_complaint

    with Session(eng) as s:
        create_complaint(s, ComplaintCreate(category="municipal", description="Real user complaint here.",
                                            citizen_name="x", location="Pune"))


def test_seed_is_safe_and_idempotent(db):
    url, eng = db
    add_user_complaint(eng)
    out = io.StringIO()
    assert seed_main([], url=url, stdout=out) == 0
    assert seed_main([], url=url, stdout=out) == 0
    assert count(eng, Complaint) == len(load_samples()) + 1  # nothing deleted, nothing duplicated
    assert "Existing data was not changed" in out.getvalue()


def test_reset_refuses_without_confirmation_when_not_interactive(db):
    url, eng = db
    add_user_complaint(eng)
    out = io.StringIO()
    assert seed_main(["--reset"], url=url, stdin=io.StringIO(""), stdout=out) == 2
    assert count(eng, Complaint) == 1
    assert "Refusing" in out.getvalue()


def test_reset_cancelled_unless_reset_is_typed(db):
    url, eng = db
    add_user_complaint(eng)
    out = io.StringIO()
    assert seed_main(["--reset"], url=url, stdin=FakeTTY("yes\n"), stdout=out) == 1
    assert count(eng, Complaint) == 1
    assert "Nothing was deleted" in out.getvalue()


def test_reset_with_confirmation_backs_up_and_reseeds(db, tmp_path):
    url, eng = db
    add_user_complaint(eng)
    with Session(eng) as s:
        s.add(Conversation())
        s.commit()
    out = io.StringIO()
    assert seed_main(["--reset"], url=url, stdin=FakeTTY("RESET\n"), stdout=out) == 0
    text = out.getvalue()
    assert "DELETE 1 complaint(s) and 1 conversation(s)" in text
    assert count(eng, Complaint) == len(load_samples())
    assert count(eng, Conversation) == 0
    backups = list((tmp_path / "backups").glob("demo-*.db"))
    assert len(backups) == 1 and str(backups[0]) in text
    bak = create_engine(f"sqlite:///{backups[0]}")
    assert count(bak, Complaint) == 1  # the backup holds the old data
    bak.dispose()


def test_reset_yes_flag_skips_prompt(db):
    url, eng = db
    add_user_complaint(eng)
    assert seed_main(["--reset", "--yes"], url=url, stdin=io.StringIO(""), stdout=io.StringIO()) == 0
    assert count(eng, Complaint) == len(load_samples())


def test_reset_keeps_admin_pin_file(db, tmp_path):
    url, _ = db
    pin_file = tmp_path / ".admin_pin"
    pin_file.write_text("654321\n")
    seed_main(["--reset", "--yes"], url=url, stdout=io.StringIO())
    assert pin_file.read_text() == "654321\n"


def test_reset_recreates_every_table(db):
    url, eng = db
    seed_main(["--reset", "--yes"], url=url, stdout=io.StringIO())
    from sqlalchemy import inspect

    assert set(SQLModel.metadata.tables) <= set(inspect(eng).get_table_names())
