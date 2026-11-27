"""Deployment hardening: trusted-proxy client IPs, shared lockout store, required notes, PIN never echoed."""

from contextlib import contextmanager
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, func, select
from starlette.requests import Request

from app.config import Settings, get_settings
from app.db import get_session
from app.deps import MAX_FAILURES, WINDOW, client_ip
from app.domain import Status, utcnow
from app.main import app
from app.models import AdminAuthFailure
from app.services.complaints import update_status
from tests.conftest import complaint_payload

BAD = {"X-Admin-Pin": "0000"}


def fake_request(peer: str, xff: list[str] | None = None) -> Request:
    headers = [(b"x-forwarded-for", v.encode()) for v in (xff or [])]
    return Request({"type": "http", "headers": headers, "client": (peer, 1234), "method": "GET", "path": "/"})


# ---------------------------------------------------------------- client identification


@pytest.mark.parametrize(
    "trusted,peer,xff,expected",
    [
        ("", "203.0.113.9", ["1.2.3.4"], "203.0.113.9"),  # no trusted proxies: header ignored
        ("10.0.0.1", "203.0.113.9", ["1.2.3.4"], "203.0.113.9"),  # peer not trusted: header ignored
        ("10.0.0.1", "10.0.0.1", ["198.51.100.7"], "198.51.100.7"),  # our proxy: use its header
        ("10.0.0.1", "10.0.0.1", ["6.6.6.6, 198.51.100.7"], "198.51.100.7"),  # spoofed left part ignored
        ("10.0.0.0/8", "10.0.0.1", ["198.51.100.7, 10.2.3.4"], "198.51.100.7"),  # proxy chain, CIDR
        ("10.0.0.1", "10.0.0.1", ["not-an-ip, 198.51.100.7"], "198.51.100.7"),
        ("10.0.0.1", "10.0.0.1", ["198.51.100.7, garbage"], "10.0.0.1"),  # unparseable hop stops the walk
        ("10.0.0.1", "10.0.0.1", [], "10.0.0.1"),  # trusted proxy without header
        ("10.0.0.1", "10.0.0.1", ["10.0.0.1"], "10.0.0.1"),
        ("::1", "::1", ["2001:db8::5"], "2001:db8::5"),
        ("127.0.0.1", "10.0.0.1", ["1.1.1.1"], "10.0.0.1"),
        ("10.0.0.1", "10.0.0.1", ["1.1.1.1", "198.51.100.7"], "198.51.100.7"),  # repeated headers joined
    ],
)
def test_client_ip(trusted, peer, xff, expected):
    assert client_ip(fake_request(peer, xff), Settings(trusted_proxies=trusted)) == expected


def test_trusted_proxy_setting_parses_ips_and_cidrs():
    nets = Settings(trusted_proxies=" 127.0.0.1, ::1 ,10.0.0.0/8 ").trusted_proxy_networks
    assert [str(n) for n in nets] == ["127.0.0.1/32", "::1/128", "10.0.0.0/8"]
    assert Settings().trusted_proxy_networks == []  # safe default: trust nobody


# ---------------------------------------------------------------- lockout over HTTP


@contextmanager
def http(engine, peer: str, trusted: str = ""):
    def session_override():
        with Session(engine) as s:
            yield s

    app.dependency_overrides[get_session] = session_override
    app.dependency_overrides[get_settings] = lambda: Settings(trusted_proxies=trusted, admin_pin="1234")
    try:
        with TestClient(app, client=(peer, 50000)) as c:
            yield c
    finally:
        app.dependency_overrides.clear()


def fail(c, n, headers=None):
    return [c.get("/api/admin/session", headers={**BAD, **(headers or {})}).status_code for _ in range(n)]


def test_spoofed_forwarded_for_cannot_dodge_lockout(engine):
    with http(engine, "203.0.113.9") as c:
        codes = [c.get("/api/admin/session", headers={**BAD, "X-Forwarded-For": f"1.1.1.{i}"}).status_code
                 for i in range(MAX_FAILURES + 2)]
    assert codes[:MAX_FAILURES] == [401] * MAX_FAILURES
    assert codes[MAX_FAILURES:] == [429, 429]


def test_behind_trusted_proxy_each_client_has_its_own_limit(engine):
    with http(engine, "127.0.0.1", trusted="127.0.0.1") as c:
        assert fail(c, MAX_FAILURES + 1, {"X-Forwarded-For": "198.51.100.7"})[-1] == 429
        # A different real client behind the same proxy is not locked out.
        res = c.get("/api/admin/session", headers={"X-Admin-Pin": "1234", "X-Forwarded-For": "198.51.100.8"})
        assert res.status_code == 200


def test_without_trusting_the_proxy_everyone_behind_it_shares_one_limit(engine):
    with http(engine, "127.0.0.1") as c:
        fail(c, MAX_FAILURES, {"X-Forwarded-For": "198.51.100.7"})
        res = c.get("/api/admin/session", headers={"X-Admin-Pin": "1234", "X-Forwarded-For": "198.51.100.8"})
        assert res.status_code == 429


def test_lockout_is_stored_in_the_database_and_survives_restart(engine):
    with http(engine, "203.0.113.9") as c:
        fail(c, MAX_FAILURES)
    with Session(engine) as s:
        assert s.exec(select(func.count()).select_from(AdminAuthFailure)).one() == MAX_FAILURES
    # A new client/app instance (another worker, or after a restart) sees the same lockout.
    with http(engine, "203.0.113.9") as c:
        assert c.get("/api/admin/session", headers={"X-Admin-Pin": "1234"}).status_code == 429
    with http(engine, "203.0.113.10") as c:
        assert c.get("/api/admin/session", headers={"X-Admin-Pin": "1234"}).status_code == 200


def test_old_failures_expire(engine):
    old = utcnow() - WINDOW - timedelta(seconds=1)
    with Session(engine) as s:
        for _ in range(MAX_FAILURES):
            s.add(AdminAuthFailure(client_key="203.0.113.9", failed_at=old))
        s.commit()
    with http(engine, "203.0.113.9") as c:
        assert c.get("/api/admin/session", headers={"X-Admin-Pin": "1234"}).status_code == 200
    with Session(engine) as s:
        assert s.exec(select(func.count()).select_from(AdminAuthFailure)).one() == 0  # cleaned up


def test_success_clears_that_clients_failures_only(engine):
    with http(engine, "203.0.113.9") as c:
        fail(c, 3)
    with http(engine, "203.0.113.10") as c:
        fail(c, 2)
        assert c.get("/api/admin/session", headers={"X-Admin-Pin": "1234"}).status_code == 200
    with Session(engine) as s:
        keys = s.exec(select(AdminAuthFailure.client_key)).all()
    assert keys == ["203.0.113.9"] * 3


# ---------------------------------------------------------------- status notes


@pytest.mark.parametrize("body", [{"status": "acknowledged"}, {"status": "acknowledged", "note": None},
                                  {"status": "acknowledged", "note": ""}, {"status": "acknowledged", "note": "   "},
                                  {"status": "acknowledged", "note": "ok"}])
def test_api_rejects_status_change_without_a_real_note(client, admin, make_complaint, body):
    c = make_complaint()
    res = client.patch(f"/api/complaints/{c['id']}/status", json=body, headers=admin)
    assert res.status_code == 422
    assert client.get(f"/api/complaints/{c['id']}", headers=admin).json()["status"] == "new"
    assert len(client.get(f"/api/complaints/{c['id']}/history", headers=admin).json()) == 1


def test_api_accepts_status_change_with_note(client, admin, make_complaint):
    c = make_complaint()
    res = client.patch(f"/api/complaints/{c['id']}/status", json={"status": "acknowledged", "note": "Ward office informed"},
                       headers=admin)
    assert res.status_code == 200
    assert client.get(f"/api/complaints/{c['id']}/history", headers=admin).json()[-1]["note"] == "Ward office informed"


def test_internal_service_still_allows_system_changes_without_note(session):
    """Seeding and the conversation engine call the service directly; only the HTTP API requires a note."""
    from app.schemas import ComplaintCreate
    from app.services.complaints import create_complaint

    c = create_complaint(session, ComplaintCreate(**complaint_payload()))
    assert update_status(session, c.id, Status.ACKNOWLEDGED).status is Status.ACKNOWLEDGED


# ---------------------------------------------------------------- PIN never exposed


@pytest.mark.parametrize("pin", ["98765", "1234x", "secret-pin"])
def test_wrong_pin_is_never_echoed(client, pin):
    res = client.get("/api/admin/stats", headers={"X-Admin-Pin": pin})
    assert res.status_code == 401
    assert pin not in res.text and "1234" not in res.text
    assert all(pin not in v for v in res.headers.values())


def test_correct_pin_is_not_in_error_responses(client, admin):
    for res in (client.get("/api/complaints/999", headers=admin),
                client.patch("/api/complaints/999/status", json={"status": "x"}, headers=admin),
                client.get("/api/complaints?limit=0", headers=admin)):
        assert res.status_code in (404, 422)
        assert "1234" not in res.text


def test_admin_responses_are_not_cacheable(client, admin, make_complaint):
    make_complaint()
    for path in ("/api/admin/stats", "/api/complaints", "/api/admin/session"):
        assert client.get(path, headers=admin).headers["cache-control"] == "no-store"
    assert client.get("/api/admin/stats").headers["cache-control"] == "no-store"  # even the 401
    assert client.get("/api/complaints").headers["cache-control"] == "no-store"
    assert client.post("/api/conversations", json={}).headers["cache-control"] == "no-store"
