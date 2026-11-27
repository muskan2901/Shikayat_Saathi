import pytest

from app.domain import ALLOWED_TRANSITIONS, Status


def patch_status(client, admin, cid, status, **extra):
    body = {"status": status, "note": f"Moved to {status}", **extra}
    return client.patch(f"/api/complaints/{cid}/status", json=body, headers=admin)


def test_status_update(client, admin, make_complaint):
    c = make_complaint()
    res = patch_status(client, admin, c["id"], "acknowledged", note="Looking into it")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "acknowledged"
    assert body["created_at"] == c["created_at"]
    assert body["updated_at"] > c["updated_at"]


def test_full_lifecycle_and_history(client, admin, make_complaint):
    c = make_complaint()
    for s in ["acknowledged", "in_progress", "escalated", "resolved", "closed"]:
        assert patch_status(client, admin, c["id"], s, note=f"to {s}", changed_by="officer-7").status_code == 200

    history = client.get(f"/api/complaints/{c['id']}/history", headers=admin).json()
    assert [(h["old_status"], h["new_status"]) for h in history] == [
        (None, "new"),
        ("new", "acknowledged"),
        ("acknowledged", "in_progress"),
        ("in_progress", "escalated"),
        ("escalated", "resolved"),
        ("resolved", "closed"),
    ]
    assert history[0]["changed_by"] == "citizen"
    assert all(h["changed_by"] == "officer-7" for h in history[1:])
    assert history[2]["note"] == "to in_progress"
    times = [h["changed_at"] for h in history]
    assert times == sorted(times)

    final = client.get(f"/api/complaints/{c['id']}", headers=admin).json()
    assert final["created_at"] == c["created_at"]


def test_history_for_missing_complaint_404(client, admin):
    assert client.get("/api/complaints/404/history", headers=admin).status_code == 404


def test_status_update_missing_complaint_404(client, admin):
    assert patch_status(client, admin, 404, "acknowledged").status_code == 404


INVALID = [
    (old, new)
    for old in Status
    for new in Status
    if new not in ALLOWED_TRANSITIONS[old]
]


@pytest.mark.parametrize(
    "path_to_old,invalid_new",
    [
        ([], "new"),  # same status
        ([], "resolved"),  # skip ahead
        ([], "closed"),
        ([], "escalated"),
        (["acknowledged"], "new"),  # go backwards
        (["in_progress"], "rejected"),
        (["rejected"], "in_progress"),
        (["in_progress", "resolved", "closed"], "in_progress"),  # closed is terminal
        (["in_progress", "resolved", "closed"], "new"),
    ],
)
def test_invalid_transitions_rejected(client, admin, make_complaint, path_to_old, invalid_new):
    c = make_complaint()
    for s in path_to_old:
        assert patch_status(client, admin, c["id"], s).status_code == 200
    before = client.get(f"/api/complaints/{c['id']}/history", headers=admin).json()

    res = patch_status(client, admin, c["id"], invalid_new)
    assert res.status_code == 409
    body = res.json()
    assert body["requested_status"] == invalid_new
    assert "Cannot change status" in body["detail"]

    # No side effects: status and history unchanged.
    after = client.get(f"/api/complaints/{c['id']}/history", headers=admin).json()
    assert after == before


def test_transition_table_covers_every_status():
    assert set(ALLOWED_TRANSITIONS) == set(Status)
    assert ALLOWED_TRANSITIONS[Status.CLOSED] == frozenset()
    assert all(old not in targets for old, targets in ALLOWED_TRANSITIONS.items())  # no self-loops
    assert len(INVALID) > 0


@pytest.mark.parametrize("body", [{"status": "done", "note": "valid note"}, {}, {"status": "acknowledged", "note": "x" * 501},
                                  {"status": "acknowledged", "note": "valid note", "changed_by": ""},
                                  {"status": "acknowledged"}, {"status": "acknowledged", "note": ""},
                                  {"status": "acknowledged", "note": "  "}, {"status": "acknowledged", "note": "ok"}])
def test_status_update_validation(client, admin, make_complaint, body):
    c = make_complaint()
    res = client.patch(f"/api/complaints/{c['id']}/status", json=body, headers=admin)
    assert res.status_code == 422


def test_admin_priority_override(client, admin, make_complaint):
    c = make_complaint()
    res = client.patch(f"/api/complaints/{c['id']}/priority", json={"priority": "high", "reason": "Hospital road"}, headers=admin)
    assert res.status_code == 200
    body = res.json()
    assert body["priority"] == "high"
    assert body["priority_source"] == "admin"
    assert body["created_at"] == c["created_at"]
    assert client.patch(f"/api/complaints/{c['id']}/priority", json={"priority": "urgent", "reason": "x" * 5},
                        headers=admin).status_code == 422
