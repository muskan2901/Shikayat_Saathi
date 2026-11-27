from collections import Counter

from sqlmodel import func, select

from app.domain import Category, Priority, Status
from app.models import Complaint, StatusEvent
from app.seed import load_samples, seed, status_path


def test_seed_is_idempotent(session):
    n = len(load_samples())
    assert n >= 12
    assert seed(session) == n
    assert seed(session) == 0
    assert seed(session) == 0
    assert session.exec(select(func.count()).select_from(Complaint)).one() == n
    events_after_first = session.exec(select(func.count()).select_from(StatusEvent)).one()
    seed(session)
    assert session.exec(select(func.count()).select_from(StatusEvent)).one() == events_after_first


def test_seed_coverage(session):
    seed(session)
    rows = session.exec(select(Complaint)).all()
    cats = Counter(c.category for c in rows)
    assert set(cats) == set(Category)
    assert all(v >= 3 for v in cats.values())
    assert {c.priority for c in rows} == set(Priority)
    assert len({c.status for c in rows}) >= 6
    assert len({c.location.split(",")[-1].strip() for c in rows}) >= 8  # varied states
    assert all(c.ticket_id.startswith("SIM-SS-") for c in rows)


def test_seeded_statuses_have_valid_history(session):
    seed(session)
    for c in session.exec(select(Complaint)).all():
        events = session.exec(
            select(StatusEvent).where(StatusEvent.complaint_id == c.id).order_by(StatusEvent.changed_at)
        ).all()
        assert events[0].old_status is None and events[0].new_status is Status.NEW
        assert events[-1].new_status == c.status
        for prev, cur in zip(events, events[1:]):
            assert cur.old_status == prev.new_status


def test_closed_sample_goes_through_resolved(session):
    seed(session)
    closed = session.exec(select(Complaint).where(Complaint.status == Status.CLOSED)).first()
    assert closed is not None
    events = session.exec(select(StatusEvent).where(StatusEvent.complaint_id == closed.id)).all()
    assert Status.RESOLVED in {e.new_status for e in events}
    assert Status.REJECTED not in {e.new_status for e in events}


def test_status_path():
    assert status_path(Status.NEW) == []
    assert status_path(Status.RESOLVED) == [Status.IN_PROGRESS, Status.RESOLVED]
    assert status_path(Status.ESCALATED) == [Status.ACKNOWLEDGED, Status.ESCALATED]
