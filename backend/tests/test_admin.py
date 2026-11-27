"""Milestone 4 admin API: session check, stats, search, transitions, priority override log, drafts, lockout."""

import pytest
from sqlmodel import Session

from app.deps import MAX_FAILURES
from app.domain import Status
from app.seed import load_samples, seed
from tests.conftest import complaint_payload

BANNER = "DRAFT — NOT SENT TO ANY GOVERNMENT DEPARTMENT"


@pytest.fixture()
def seeded(engine):
    with Session(engine) as s:
        seed(s)
    return len(load_samples())


# ---------------------------------------------------------------- session / auth


def test_admin_session_accepts_correct_pin_and_returns_no_citizen_data(client, admin):
    res = client.get("/api/admin/session", headers=admin)
    assert res.status_code == 200
    assert res.json() == {"authenticated": True, "demo_only": True, "note": "Shared demo PIN. Not real authentication."}


@pytest.mark.parametrize("headers", [{}, {"X-Admin-Pin": "0000"}, {"X-Admin-Pin": "12345"}, {"X-Admin-Pin": " 1234"}])
def test_admin_session_rejects_wrong_pin(client, headers):
    res = client.get("/api/admin/session", headers=headers)
    assert res.status_code == 401
    assert "1234" not in res.text


def test_repeated_wrong_pins_are_locked_out(client, admin):
    for _ in range(MAX_FAILURES):
        assert client.get("/api/admin/session", headers={"X-Admin-Pin": "0000"}).status_code == 401
    res = client.get("/api/admin/session", headers={"X-Admin-Pin": "0000"})
    assert res.status_code == 429
    assert int(res.headers["Retry-After"]) > 0
    # Even the right PIN is refused during the lockout, so guessing can't continue.
    assert client.get("/api/admin/session", headers=admin).status_code == 429


def test_correct_pin_clears_earlier_failures(client, admin):
    for _ in range(MAX_FAILURES - 1):
        client.get("/api/admin/session", headers={"X-Admin-Pin": "0000"})
    assert client.get("/api/admin/session", headers=admin).status_code == 200
    for _ in range(MAX_FAILURES - 1):
        assert client.get("/api/admin/session", headers={"X-Admin-Pin": "0000"}).status_code == 401


def test_citizen_endpoints_are_not_affected_by_lockout(client):
    for _ in range(MAX_FAILURES + 1):
        client.get("/api/admin/session", headers={"X-Admin-Pin": "0000"})
    assert client.post("/api/complaints", json=complaint_payload()).status_code == 201
    assert client.post("/api/conversations", json={}).status_code == 201


# ---------------------------------------------------------------- stats


def test_stats_count_real_data(client, admin, seeded):
    body = client.get("/api/admin/stats", headers=admin).json()
    samples = load_samples()
    assert body["total"] == seeded
    assert sum(body["by_status"].values()) == seeded
    assert sum(body["by_category"].values()) == seeded
    assert sum(body["by_priority"].values()) == seeded
    assert body["by_status"]["new"] == sum(1 for x in samples if x["status"] == "new")
    assert set(body["by_status"]) == {s.value for s in Status}
    assert body["by_priority"]["critical"] == 2
    assert body["open_critical"] == 2  # manhole (in progress) and live wire (acknowledged)
    assert body["simulated"] is True


def test_stats_update_after_changes(client, admin, make_complaint):
    assert client.get("/api/admin/stats", headers=admin).json()["total"] == 0
    c = make_complaint(description="There is an open manhole near the school.")
    body = client.get("/api/admin/stats", headers=admin).json()
    assert body["total"] == 1 and body["by_priority"]["critical"] == 1 and body["open_critical"] == 1
    for s in ["in_progress", "resolved"]:
        client.patch(f"/api/complaints/{c['id']}/status", json={"status": s, "note": "test note"}, headers=admin)
    body = client.get("/api/admin/stats", headers=admin).json()
    assert body["by_status"]["resolved"] == 1 and body["open_critical"] == 0


# ---------------------------------------------------------------- search & transitions


@pytest.mark.parametrize("q,expected", [("indore", 1), ("SIM-SS", 14), ("k-east", 1), ("ward 37", 1), ("nowhere", 0), ("%", 0)])
def test_search_by_ticket_or_location(client, admin, seeded, q, expected):
    page = client.get("/api/complaints", params={"q": q, "limit": 100}, headers=admin).json()
    assert page["total"] == expected


def test_search_by_exact_ticket_id(client, admin, seeded):
    first = client.get("/api/complaints", params={"limit": 1}, headers=admin).json()["items"][0]
    page = client.get("/api/complaints", params={"q": first["ticket_id"].lower()}, headers=admin).json()
    assert [i["id"] for i in page["items"]] == [first["id"]]


def test_search_combines_with_filters(client, admin, seeded):
    page = client.get("/api/complaints", params={"q": "pradesh", "category": "municipal"}, headers=admin).json()
    assert page["total"] == 3  # Indore, Lucknow, Noida
    assert all(i["category"] == "municipal" for i in page["items"])


@pytest.mark.parametrize(
    "path,allowed",
    [([], ["acknowledged", "in_progress", "rejected"]), (["in_progress"], ["escalated", "resolved"]),
     (["in_progress", "resolved", "closed"], [])],
)
def test_allowed_transitions_follow_backend_rules(client, admin, make_complaint, path, allowed):
    c = make_complaint()
    for s in path:
        client.patch(f"/api/complaints/{c['id']}/status", json={"status": s, "note": "test note"}, headers=admin)
    body = client.get(f"/api/complaints/{c['id']}", headers=admin).json()
    assert body["allowed_transitions"] == allowed


def test_offered_transitions_are_all_accepted(client, admin, make_complaint):
    c = make_complaint()
    for target in client.get(f"/api/complaints/{c['id']}", headers=admin).json()["allowed_transitions"]:
        fresh = make_complaint()
        assert client.patch(f"/api/complaints/{fresh['id']}/status", json={"status": target, "note": "test note"}, headers=admin).status_code == 200


# ---------------------------------------------------------------- priority override


def test_priority_override_requires_reason(client, admin, make_complaint):
    c = make_complaint()
    for body in ({"priority": "high"}, {"priority": "high", "reason": ""}, {"priority": "high", "reason": "  "}):
        assert client.patch(f"/api/complaints/{c['id']}/priority", json=body, headers=admin).status_code == 422
    assert client.get(f"/api/complaints/{c['id']}", headers=admin).json()["priority_source"] == "rules"


def test_priority_override_is_logged(client, admin, make_complaint):
    c = make_complaint()
    assert c["priority"] == "medium" and c["priority_source"] == "rules"
    res = client.patch(f"/api/complaints/{c['id']}/priority",
                       json={"priority": "critical", "reason": "Near a school entrance", "changed_by": "officer-7"},
                       headers=admin)
    assert res.status_code == 200
    assert res.json()["priority"] == "critical" and res.json()["priority_source"] == "admin"
    client.patch(f"/api/complaints/{c['id']}/priority", json={"priority": "high", "reason": "Reassessed"}, headers=admin)

    log = client.get(f"/api/complaints/{c['id']}/priority-history", headers=admin).json()
    assert [(e["old_priority"], e["new_priority"], e["old_source"]) for e in log] == [
        ("medium", "critical", "rules"), ("critical", "high", "admin")]
    assert log[0]["reason"] == "Near a school entrance" and log[0]["changed_by"] == "officer-7"
    assert log[1]["changed_by"] == "admin"
    assert client.get("/api/complaints/999/priority-history", headers=admin).status_code == 404


def test_priority_override_does_not_touch_status_history(client, admin, make_complaint):
    c = make_complaint()
    client.patch(f"/api/complaints/{c['id']}/priority", json={"priority": "low", "reason": "Duplicate"}, headers=admin)
    assert len(client.get(f"/api/complaints/{c['id']}/history", headers=admin).json()) == 1


# ---------------------------------------------------------------- escalation drafts


def test_escalation_draft_contains_required_parts(client, admin, make_complaint):
    c = make_complaint(ward="Ward 37", location="Vijay Nagar, Indore, Madhya Pradesh")
    res = client.post(f"/api/complaints/{c['id']}/escalation-draft", headers=admin)
    assert res.status_code == 200
    d = res.json()
    assert d["draft"] is True and d["sent"] is False and d["disclaimer"] == BANNER
    body = d["body"]
    assert body.startswith(BANNER) and body.rstrip().endswith(BANNER)
    assert "The Municipal Commissioner\n[Name of Municipal Corporation / Nagar Nigam]\nIndore" in body
    assert c["ticket_id"] in body and c["ticket_id"] in d["subject"]
    assert "Location: Vijay Nagar, Indore, Madhya Pradesh" in body and "Ward: Ward 37" in body
    assert "Requested action:\nRepair or replace the non-functional streetlight(s)" in body
    assert "Meri gali ki light" in body  # full description
    assert "Date: " in body and "Reported on: " in body
    assert "[Name]" in body  # signature left for the admin


def test_escalation_draft_omits_phone_number(client, admin, make_complaint):
    c = make_complaint(phone="9000000001")
    body = client.post(f"/api/complaints/{c['id']}/escalation-draft", headers=admin).json()["body"]
    assert "9000000001" not in body and "+91" not in body


def test_escalation_draft_custom_recipient_and_action(client, admin, make_complaint):
    c = make_complaint()
    d = client.post(f"/api/complaints/{c['id']}/escalation-draft",
                    json={"recipient": "Zonal Officer, Zone 4", "requested_action": "Fix within 48 hours."},
                    headers=admin).json()
    assert d["recipient"] == "Zonal Officer, Zone 4"
    assert "To,\nZonal Officer, Zone 4" in d["body"] and "Fix within 48 hours." in d["body"]
    assert d["body"].startswith(BANNER)


@pytest.mark.parametrize("category,description,recipient", [
    ("cyber_fraud", "Money debited through a UPI fraud.", "Cyber Crime Cell"),
    ("electricity", "There is a live wire hanging near the school.", "Executive Engineer"),
    ("consumer", "Refund not received for my order.", "Consumer"),
])
def test_escalation_recipient_by_category(client, admin, make_complaint, category, description, recipient):
    c = make_complaint(category=category, description=description, subcategory=None)
    body = client.post(f"/api/complaints/{c['id']}/escalation-draft", headers=admin).json()["body"]
    assert recipient in body
    if c["priority"] == "critical":
        assert "treated as urgent" in body


def test_escalation_draft_is_not_stored_and_changes_nothing(client, admin, make_complaint):
    c = make_complaint()
    client.post(f"/api/complaints/{c['id']}/escalation-draft", headers=admin)
    after = client.get(f"/api/complaints/{c['id']}", headers=admin).json()
    assert after["status"] == "new" and after["updated_at"] == c["updated_at"]
    assert len(client.get(f"/api/complaints/{c['id']}/history", headers=admin).json()) == 1


def test_escalation_draft_validation_and_404(client, admin, make_complaint):
    c = make_complaint()
    assert client.post(f"/api/complaints/{c['id']}/escalation-draft", json={"recipient": "x"}, headers=admin).status_code == 422
    assert client.post(f"/api/complaints/{c['id']}/escalation-draft", json={"send": True}, headers=admin).status_code == 422
    assert client.post("/api/complaints/999/escalation-draft", headers=admin).status_code == 404
