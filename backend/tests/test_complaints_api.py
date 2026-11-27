from datetime import UTC, datetime, timedelta

import pytest

from app.domain import SIMULATED_DISCLAIMER
from app.services.tickets import TICKET_RE
from tests.conftest import complaint_payload


# --- creation ---------------------------------------------------------------


def test_create_complaint(client):
    res = client.post("/api/complaints", json=complaint_payload(phone="98765 43210"))
    assert res.status_code == 201
    body = res.json()
    assert body["id"] > 0
    assert TICKET_RE.match(body["ticket_id"])
    assert body["status"] == "new"
    assert body["priority"] == "medium"
    assert body["priority_source"] == "rules"
    assert body["phone"] == "+919876543210"
    assert body["created_at"] == body["updated_at"]
    assert body["created_at"].endswith("Z") or body["created_at"].endswith("+00:00")


def test_create_strips_whitespace(make_complaint):
    c = make_complaint(citizen_name="  Sunita  ", location="  Indore ")
    assert c["citizen_name"] == "Sunita"
    assert c["location"] == "Indore"


@pytest.mark.parametrize(
    "overrides",
    [
        {"category": "roads"},
        {"description": "short"},
        {"citizen_name": ""},
        {"location": "x"},
        {"language": "fr"},
        {"phone": "12345"},
        {"phone": "5876543210"},
        {"incident_at": (datetime.now(UTC) + timedelta(days=1)).isoformat()},
        {"priority": "critical"},  # priority is computed, not client-supplied
        {"status": "resolved"},
    ],
)
def test_create_validation_errors(client, overrides):
    res = client.post("/api/complaints", json=complaint_payload(**overrides))
    assert res.status_code == 422, overrides


def test_create_requires_no_admin_pin(client):
    assert client.post("/api/complaints", json=complaint_payload()).status_code == 201


# --- simulated labelling ----------------------------------------------------


def test_every_response_is_labelled_simulated(client, admin, make_complaint):
    c = make_complaint()
    assert c["simulated"] is True
    assert c["disclaimer"] == "SIMULATED – NOT SUBMITTED TO ANY GOVERNMENT DEPARTMENT"
    assert c["disclaimer"] == SIMULATED_DISCLAIMER
    assert c["ticket_id"].startswith("SIM-")

    detail = client.get(f"/api/complaints/{c['id']}", headers=admin).json()
    assert detail["simulated"] is True and detail["disclaimer"] == SIMULATED_DISCLAIMER

    page = client.get("/api/complaints", headers=admin).json()
    assert all(i["simulated"] is True and i["disclaimer"] == SIMULATED_DISCLAIMER for i in page["items"])

    updated = client.patch(
        f"/api/complaints/{c['id']}/status", json={"status": "acknowledged", "note": "Seen"}, headers=admin
    ).json()
    assert updated["disclaimer"] == SIMULATED_DISCLAIMER


def test_creation_history_note_says_simulated(client, admin, make_complaint):
    c = make_complaint()
    history = client.get(f"/api/complaints/{c['id']}/history", headers=admin).json()
    assert "Simulated" in history[0]["note"]


# --- retrieval ----------------------------------------------------------------


def test_get_complaint(client, admin, make_complaint):
    c = make_complaint()
    res = client.get(f"/api/complaints/{c['id']}", headers=admin)
    assert res.status_code == 200
    assert res.json() == c


def test_get_missing_complaint_404(client, admin):
    res = client.get("/api/complaints/9999", headers=admin)
    assert res.status_code == 404
    assert "9999" in res.json()["detail"]


def test_get_non_integer_id_422(client, admin):
    assert client.get("/api/complaints/abc", headers=admin).status_code == 422


# --- admin PIN ----------------------------------------------------------------


@pytest.mark.parametrize("headers", [{}, {"X-Admin-Pin": "0000"}, {"X-Admin-Pin": ""}])
@pytest.mark.parametrize(
    "method,path,body",
    [
        ("get", "/api/complaints", None),
        ("get", "/api/complaints/1", None),
        ("get", "/api/complaints/1/history", None),
        ("patch", "/api/complaints/1/status", {"status": "acknowledged", "note": "Seen"}),
        ("patch", "/api/complaints/1/priority", {"priority": "high", "reason": "test"}),
        ("get", "/api/complaints/1/priority-history", None),
        ("post", "/api/complaints/1/escalation-draft", None),
        ("get", "/api/admin/session", None),
        ("get", "/api/admin/stats", None),
    ],
)
def test_admin_endpoints_require_pin(client, make_complaint, headers, method, path, body):
    make_complaint()
    res = client.request(method, path, json=body, headers=headers)
    assert res.status_code == 401


# --- list, filter, paginate ---------------------------------------------------


@pytest.fixture()
def mixed(make_complaint):
    make_complaint()  # municipal, medium, Indore
    make_complaint(category="electricity", subcategory="billing",
                   description="Bill is 8400 this month, usually 1200.", location="Malviya Nagar, Jaipur", ward=None)
    make_complaint(category="cyber_fraud", subcategory="upi_fraud",
                   description="Scanned a QR code and lost 18,500 rupees.", location="Kothrud, Pune", ward=None)
    make_complaint(category="consumer", subcategory="refund",
                   description="Refund of 3,299 not received after return.", location="Lajpat Nagar, Delhi", ward=None)
    make_complaint(description="There is an open manhole near the bus stop.", location="Andheri East, Mumbai",
                   ward="K-East")


def test_list_returns_all_newest_first(client, admin, mixed):
    page = client.get("/api/complaints", headers=admin).json()
    assert page["total"] == 5
    assert len(page["items"]) == 5
    ids = [i["id"] for i in page["items"]]
    assert ids == sorted(ids, reverse=True)


@pytest.mark.parametrize(
    "params,expected",
    [
        ({"category": "municipal"}, 2),
        ({"category": "cyber_fraud"}, 1),
        ({"priority": "critical"}, 1),
        ({"priority": "high"}, 1),
        ({"priority": "low"}, 1),
        ({"status": "new"}, 5),
        ({"status": "resolved"}, 0),
        ({"location": "indore"}, 1),
        ({"location": "PUNE"}, 1),
        ({"location": "k-east"}, 1),  # matches ward
        ({"location": "%"}, 0),  # LIKE wildcards are escaped
        ({"category": "municipal", "priority": "critical"}, 1),
    ],
)
def test_list_filters(client, admin, mixed, params, expected):
    page = client.get("/api/complaints", params=params, headers=admin).json()
    assert page["total"] == expected
    assert len(page["items"]) == expected


def test_list_invalid_filter_422(client, admin):
    assert client.get("/api/complaints", params={"status": "done"}, headers=admin).status_code == 422


def test_pagination(client, admin, mixed):
    p1 = client.get("/api/complaints", params={"limit": 2, "offset": 0}, headers=admin).json()
    p2 = client.get("/api/complaints", params={"limit": 2, "offset": 2}, headers=admin).json()
    p3 = client.get("/api/complaints", params={"limit": 2, "offset": 4}, headers=admin).json()
    assert [p["total"] for p in (p1, p2, p3)] == [5, 5, 5]
    assert [len(p["items"]) for p in (p1, p2, p3)] == [2, 2, 1]
    assert (p1["limit"], p1["offset"]) == (2, 0)
    all_ids = [i["id"] for p in (p1, p2, p3) for i in p["items"]]
    assert len(set(all_ids)) == 5


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 101}, {"offset": -1}])
def test_pagination_bounds(client, admin, params):
    assert client.get("/api/complaints", params=params, headers=admin).status_code == 422
