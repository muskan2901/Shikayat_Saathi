from datetime import UTC, datetime

from app.domain import Category
from app.schemas import ComplaintCreate
from app.services.complaints import create_complaint
from app.services.tickets import TICKET_RE, next_ticket_id, ticket_prefix


def _data():
    return ComplaintCreate(
        category=Category.MUNICIPAL,
        description="Streetlight not working for a month.",
        citizen_name="Test",
        location="Indore",
    )


def test_ticket_format_and_uniqueness(client):
    from tests.conftest import complaint_payload

    ids = [client.post("/api/complaints", json=complaint_payload()).json()["ticket_id"] for _ in range(25)]
    assert len(set(ids)) == 25
    assert all(TICKET_RE.match(t) for t in ids)
    seqs = sorted(int(t.rsplit("-", 1)[1]) for t in ids)
    assert seqs == list(range(1, 26))


def test_ticket_date_uses_india_calendar_day():
    # 20:00 UTC on 1 Jan is 01:30 IST on 2 Jan.
    assert ticket_prefix(datetime(2025, 1, 1, 20, 0, tzinfo=UTC)) == "SIM-SS-20250102-"
    assert ticket_prefix(datetime(2025, 1, 1, 10, 0, tzinfo=UTC)) == "SIM-SS-20250101-"


def test_sequence_restarts_each_day(session):
    d1 = datetime(2025, 3, 1, 6, 0, tzinfo=UTC)
    d2 = datetime(2025, 3, 2, 6, 0, tzinfo=UTC)
    a = create_complaint(session, _data(), created_at=d1)
    b = create_complaint(session, _data(), created_at=d1)
    c = create_complaint(session, _data(), created_at=d2)
    assert a.ticket_id == "SIM-SS-20250301-0001"
    assert b.ticket_id == "SIM-SS-20250301-0002"
    assert c.ticket_id == "SIM-SS-20250302-0001"
    assert next_ticket_id(session, d1) == "SIM-SS-20250301-0003"
