"""Complaint business logic. Routers stay thin; the conversation engine will call these directly."""

from collections.abc import Sequence
from datetime import datetime

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, func, or_, select

from app.domain import Category, Priority, PrioritySource, Status, as_utc, can_transition, utcnow
from app.models import Complaint, PriorityEvent, StatusEvent
from app.schemas import ComplaintCreate
from app.services.priority import compute_priority
from app.services.tickets import next_ticket_id

_TICKET_RETRIES = 5


class ComplaintNotFoundError(Exception):
    def __init__(self, complaint_id: int):
        super().__init__(f"Complaint {complaint_id} not found")
        self.complaint_id = complaint_id


class InvalidTransitionError(Exception):
    def __init__(self, old: Status, new: Status):
        super().__init__(f"Cannot change status from '{old}' to '{new}'")
        self.old, self.new = old, new


def create_complaint(
    session: Session,
    data: ComplaintCreate,
    *,
    created_at: datetime | None = None,
    seed_key: str | None = None,
    created_by: str = "citizen",
    conversation_id: str | None = None,
) -> Complaint:
    created = as_utc(created_at) if created_at else utcnow()
    priority = compute_priority(
        data.category, data.description, data.subcategory, data.incident_at, reported_at=created
    )

    for attempt in range(_TICKET_RETRIES):
        complaint = Complaint(
            **data.model_dump(),
            ticket_id=next_ticket_id(session, created),
            priority=priority,
            priority_source=PrioritySource.RULES,
            status=Status.NEW,
            seed_key=seed_key,
            conversation_id=conversation_id,
            created_at=created,
            updated_at=created,
        )
        session.add(complaint)
        try:
            session.flush()
        except IntegrityError:
            session.rollback()
            if attempt == _TICKET_RETRIES - 1:
                raise
            continue
        session.add(
            StatusEvent(
                complaint_id=complaint.id,  # type: ignore[arg-type]
                old_status=None,
                new_status=Status.NEW,
                note="Simulated complaint created",
                changed_at=created,
                changed_by=created_by,
            )
        )
        session.commit()
        session.refresh(complaint)
        return complaint
    raise RuntimeError("unreachable")


def list_complaints(
    session: Session,
    *,
    category: Category | None = None,
    status: Status | None = None,
    priority: Priority | None = None,
    location: str | None = None,
    q: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> tuple[Sequence[Complaint], int]:
    filters = []
    if q and q.strip():
        needle = q.strip().lower()
        filters.append(
            or_(
                func.lower(col(Complaint.ticket_id)).contains(needle, autoescape=True),
                func.lower(col(Complaint.location)).contains(needle, autoescape=True),
                func.lower(col(Complaint.ward)).contains(needle, autoescape=True),
            )
        )
    if category:
        filters.append(Complaint.category == category)
    if status:
        filters.append(Complaint.status == status)
    if priority:
        filters.append(Complaint.priority == priority)
    if location and location.strip():
        needle = location.strip().lower()
        filters.append(
            or_(
                func.lower(col(Complaint.location)).contains(needle, autoescape=True),
                func.lower(col(Complaint.ward)).contains(needle, autoescape=True),
            )
        )

    total = session.exec(select(func.count()).select_from(Complaint).where(*filters)).one()
    items = session.exec(
        select(Complaint)
        .where(*filters)
        .order_by(col(Complaint.created_at).desc(), col(Complaint.id).desc())
        .offset(offset)
        .limit(limit)
    ).all()
    return items, total


def get_complaint(session: Session, complaint_id: int) -> Complaint:
    complaint = session.get(Complaint, complaint_id)
    if complaint is None:
        raise ComplaintNotFoundError(complaint_id)
    return complaint


def update_status(
    session: Session,
    complaint_id: int,
    new_status: Status,
    *,
    note: str | None = None,
    changed_by: str = "admin",
    at: datetime | None = None,
) -> Complaint:
    complaint = get_complaint(session, complaint_id)
    old_status = complaint.status
    if not can_transition(old_status, new_status):
        raise InvalidTransitionError(old_status, new_status)

    now = as_utc(at) if at else utcnow()
    complaint.status = new_status
    complaint.updated_at = now  # created_at is never modified
    session.add(complaint)
    session.add(
        StatusEvent(
            complaint_id=complaint_id,
            old_status=old_status,
            new_status=new_status,
            note=note,
            changed_at=now,
            changed_by=changed_by,
        )
    )
    session.commit()
    session.refresh(complaint)
    return complaint


def update_priority(
    session: Session,
    complaint_id: int,
    priority: Priority,
    *,
    reason: str = "Admin override",
    changed_by: str = "admin",
    at: datetime | None = None,
) -> Complaint:
    """Admin override of the rule-based priority. Logged with the reason in PriorityEvent."""
    complaint = get_complaint(session, complaint_id)
    now = as_utc(at) if at else utcnow()
    session.add(
        PriorityEvent(
            complaint_id=complaint_id,
            old_priority=complaint.priority,
            new_priority=priority,
            old_source=complaint.priority_source,
            reason=reason,
            changed_at=now,
            changed_by=changed_by,
        )
    )
    complaint.priority = priority
    complaint.priority_source = PrioritySource.ADMIN
    complaint.updated_at = now
    session.add(complaint)
    session.commit()
    session.refresh(complaint)
    return complaint


def get_priority_history(session: Session, complaint_id: int) -> Sequence[PriorityEvent]:
    get_complaint(session, complaint_id)
    return session.exec(
        select(PriorityEvent)
        .where(PriorityEvent.complaint_id == complaint_id)
        .order_by(col(PriorityEvent.changed_at), col(PriorityEvent.id))
    ).all()


_CLOSED = (Status.RESOLVED, Status.REJECTED, Status.CLOSED)


def stats(session: Session) -> dict:
    """Counts computed in SQL from the complaints table."""
    def grouped(column) -> dict:
        return dict(session.exec(select(column, func.count()).group_by(column)).all())

    by_status, by_category, by_priority = grouped(Complaint.status), grouped(Complaint.category), grouped(Complaint.priority)
    open_critical = session.exec(
        select(func.count()).select_from(Complaint).where(
            Complaint.priority == Priority.CRITICAL, col(Complaint.status).not_in(_CLOSED)
        )
    ).one()
    return {
        "total": sum(by_status.values()),
        "by_status": {s: by_status.get(s, 0) for s in Status},
        "by_category": {c: by_category.get(c, 0) for c in Category},
        "by_priority": {p: by_priority.get(p, 0) for p in Priority},
        "open_critical": open_critical,
    }


def get_history(session: Session, complaint_id: int) -> Sequence[StatusEvent]:
    get_complaint(session, complaint_id)  # 404 if missing
    return session.exec(
        select(StatusEvent)
        .where(StatusEvent.complaint_id == complaint_id)
        .order_by(col(StatusEvent.changed_at), col(StatusEvent.id))
    ).all()
