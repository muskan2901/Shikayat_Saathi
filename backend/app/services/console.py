"""Console (officer / admin) complaint queries and actions. Every query goes through app.authz."""

import logging
import re
import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import ColumnElement, and_, case, exists, false, or_
from sqlmodel import Session, col, func, select

from app.config import get_settings
from app.authz import Principal, principal_for, scope_clause
from app.console_models import (
    AppUser, AssignmentEvent, CallBridge, CallRecord, CitizenFollowup, ComplaintAssignee, FollowUpAttempt,
    FollowUpTask, GeoArea, GeoDistrict, GeoState, Note, NotificationOutbox, Office,
)
from app.domain import ALLOWED_TRANSITIONS, IST, SIMULATED_DISCLAIMER, Priority, Status, as_utc, can_transition, utcnow
from app.engine.safety import redact_sensitive
from app.models import Complaint, PriorityEvent, StatusEvent
from app.national.departments import DEPARTMENTS, OPEN_STATUSES, TERMINAL_STATUSES, subcategory_label
from app.national.spoken import status_spoken, ticket_id_spoken
from app.phone import PhoneDecryptError, decrypt_phone, mask
from app.services import complaints as legacy
from app.services import followups, notifier, voice_provider
from app.services.routing import add_assignee, open_load

log = logging.getLogger(__name__)

SLA_STATES = ("breached", "due_soon", "due_24h", "due_today", "ok", "on_track", "met", "missed", "any")
SOURCES = ("web", "voice", "admin")
SORTS = ("-created_at", "created_at", "sla", "-priority", "-updated_at")
CALLBACK_STATES = ("due", "delivered", "failed")
CALLBACK_DELIVERED = "connected_and_delivered"
# A ticket id pasted inside a sentence ("Your ref SS-MP-261129-PD4JX2.").
_TICKET_IN_TEXT = re.compile(r"\b(SIM-SS-\d{8}-\d{4}|SS-[A-Z]{2,3}-\d{6}-[A-Z0-9]{6})\b", re.IGNORECASE)
# The spoken suffix as the citizen reads it back: single characters separated by spaces ("H B M Z C 9").
_SPOKEN_RUN = re.compile(r"(?<!\S)(?:[A-Za-z0-9] +){3,}[A-Za-z0-9](?!\S)")


class ConsoleError(Exception):
    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code, self.message = status_code, message


@dataclass
class Filters:
    state: list[int] = field(default_factory=list)
    district: list[int] = field(default_factory=list)
    area: list[int] = field(default_factory=list)
    department: list[str] = field(default_factory=list)
    subcategory: list[str] = field(default_factory=list)
    status: list[str] = field(default_factory=list)
    priority: list[str] = field(default_factory=list)
    sla: str | None = None
    date_from: date | None = None
    date_to: date | None = None
    date_field: str = "created"
    language: list[str] = field(default_factory=list)
    source: list[str] = field(default_factory=list)
    q: str | None = None
    assigned_to_me: bool = False
    unassigned: bool = False
    office_id: int | None = None
    routing_level: list[str] = field(default_factory=list)
    callback: str | None = None  # due|delivered|failed: complaints with a citizen-update call in that state


def _day_bounds(d_from: date | None, d_to: date | None) -> tuple[datetime | None, datetime | None]:
    # SQLite stores UTC wall time, so every bound must be converted to UTC before comparing.
    start = datetime.combine(d_from, time.min, tzinfo=IST).astimezone(UTC) if d_from else None
    end = datetime.combine(d_to + timedelta(days=1), time.min, tzinfo=IST).astimezone(UTC) if d_to else None
    return start, end


def open_clause() -> ColumnElement[bool]:
    return col(Complaint.status).in_(OPEN_STATUSES)


def sla_clause(state: str, now: datetime) -> ColumnElement[bool] | None:
    due = col(Complaint.sla_due_at)
    if state == "breached":
        return and_(open_clause(), due < now)
    if state in ("due_soon", "due_24h"):
        return and_(open_clause(), due >= now, due < now + timedelta(hours=24))
    if state == "due_today":
        end = datetime.combine(now.astimezone(IST).date() + timedelta(days=1), time.min, tzinfo=IST).astimezone(UTC)
        return and_(open_clause(), due >= now, due < end)
    if state in ("ok", "on_track"):
        return and_(open_clause(), or_(due.is_(None), due >= now + timedelta(hours=24)))
    if state == "met":
        return and_(col(Complaint.status).in_(TERMINAL_STATUSES), col(Complaint.sla_breached_at).is_(None))
    if state == "missed":
        return and_(col(Complaint.status).in_(TERMINAL_STATUSES), col(Complaint.sla_breached_at).is_not(None))
    return None


def date_clauses(f: Filters) -> list:
    """The from/to window on the chosen date field (created or resolved). Empty when no window is set."""
    if not (f.date_from or f.date_to):
        return []
    start, end = _day_bounds(f.date_from, f.date_to)
    column = col(Complaint.resolved_at) if f.date_field == "resolved" else col(Complaint.created_at)
    out = []
    if start:
        out.append(column >= start)
    if end:
        out.append(column < end)
    return out


def search_clause(q: str) -> ColumnElement[bool] | None:
    """Free-text search: ticket id (full, suffix, spoken "H B M Z C 9", or pasted inside a sentence), place,
    summary and description. Case-insensitive."""
    needle = q.strip().lower()
    if not needle:
        return None
    fields = (col(Complaint.ticket_id), col(Complaint.location), col(Complaint.location_text),
              col(Complaint.summary_en), col(Complaint.description), col(Complaint.ward))
    parts = [func.lower(c).contains(needle, autoescape=True) for c in fields]
    ticket = col(Complaint.ticket_id)
    for m in _TICKET_IN_TEXT.finditer(q):
        parts.append(ticket == m.group(1).upper())
    for m in _SPOKEN_RUN.finditer(q.strip()):
        compact = re.sub(r"\s+", "", m.group(0)).upper()
        parts.append(ticket.contains(compact, autoescape=True))
    return or_(*parts)


def callback_clause(state: str) -> ColumnElement[bool]:
    """Complaints with a citizen-update call that was due (any), delivered, or not delivered (failed)."""
    conds = [col(NotificationOutbox.complaint_id) == col(Complaint.id),
             col(NotificationOutbox.channel) == "citizen_update"]
    if state == "delivered":
        conds.append(col(NotificationOutbox.outcome) == CALLBACK_DELIVERED)
    elif state == "failed":
        conds.append(or_(col(NotificationOutbox.outcome).is_(None),
                         col(NotificationOutbox.outcome) != CALLBACK_DELIVERED))
    return exists().where(*conds)


def where_for(principal: Principal, f: Filters, now: datetime | None = None, *, skip: tuple[str, ...] = ()) -> list:
    """All WHERE clauses for a console query: the scope filter first, always, then the user's filters.
    `skip` drops named filters (used for facet counts, which apply every *other* filter)."""
    now = now or utcnow()
    w: list = []
    scope = scope_clause(principal)
    if scope is not None:
        w.append(scope)
    if f.state and "state" not in skip:
        w.append(col(Complaint.state_code).in_(f.state))
    if f.district and "district" not in skip:
        w.append(col(Complaint.district_code).in_(f.district))
    if f.area and "area" not in skip:
        w.append(col(Complaint.area_code).in_(f.area))
    if f.department and "department" not in skip:
        w.append(col(Complaint.department_code).in_(f.department))
    if f.subcategory and "subcategory" not in skip:
        w.append(col(Complaint.subcategory).in_(f.subcategory))
    if f.status and "status" not in skip:
        w.append(col(Complaint.status).in_(f.status))
    if f.priority and "priority" not in skip:
        w.append(col(Complaint.priority).in_(f.priority))
    if f.sla and f.sla != "any" and "sla" not in skip:
        clause = sla_clause(f.sla, now)
        if clause is not None:
            w.append(clause)
    if "date" not in skip:
        w.extend(date_clauses(f))
    if f.language and "language" not in skip:
        w.append(col(Complaint.language_code).in_(f.language))
    if f.source and "source" not in skip:
        w.append(func.coalesce(col(Complaint.source), "web").in_(f.source))
    if f.q:
        clause = search_clause(f.q)
        if clause is not None:
            w.append(clause)
    if f.callback and "callback" not in skip:
        w.append(callback_clause(f.callback))
    if f.assigned_to_me:
        if principal.user_id is None:
            w.append(false())
        else:
            w.append(or_(col(Complaint.primary_assignee_id) == principal.user_id, exists().where(
                col(ComplaintAssignee.complaint_id) == col(Complaint.id),
                col(ComplaintAssignee.user_id) == principal.user_id, col(ComplaintAssignee.active).is_(True))))
    if f.unassigned:
        w.append(col(Complaint.primary_assignee_id).is_(None))
    if f.office_id is not None:
        w.append(col(Complaint.office_id) == f.office_id)
    if f.routing_level:
        w.append(col(Complaint.routing_level).in_(f.routing_level))
    return w


# ------------------------------------------------------------------------------------------ name lookups
@dataclass
class Names:
    states: dict[int, GeoState]
    districts: dict[int, GeoDistrict]
    areas: dict[int, GeoArea]
    offices: dict[int, Office]
    users: dict[str, AppUser]

    @classmethod
    def load(cls, session: Session, complaints: list[Complaint] | None = None) -> "Names":
        user_ids = {c.primary_assignee_id for c in complaints or [] if c.primary_assignee_id}
        office_ids = {c.office_id for c in complaints or [] if c.office_id}
        return cls(
            states={s.lgd_code: s for s in session.exec(select(GeoState)).all()},
            districts={d.lgd_code: d for d in session.exec(select(GeoDistrict)).all()},
            areas={a.lgd_code: a for a in session.exec(select(GeoArea)).all()},
            offices={o.id: o for o in session.exec(select(Office).where(col(Office.id).in_(office_ids))).all()}  # type: ignore[misc]
            if office_ids else {},
            users={u.id: u for u in session.exec(select(AppUser).where(col(AppUser.id).in_(user_ids))).all()}
            if user_ids else {},
        )

    def geo(self, c: Complaint) -> dict:
        s, d, a = self.states.get(c.state_code or -1), self.districts.get(c.district_code or -1), self.areas.get(c.area_code or -1)
        return {
            "state": {"code": s.lgd_code, "name_en": s.name_en, "name_hi": s.name_hi, "iso": s.iso_code} if s else None,
            "district": {"code": d.lgd_code, "name_en": d.name_en, "name_hi": d.name_hi} if d else None,
            "area": {"code": a.lgd_code, "name_en": a.name_en, "name_hi": a.name_hi, "kind": a.kind} if a else None,
        }


def sla_state(c: Complaint, now: datetime) -> str | None:
    if c.status in TERMINAL_STATUSES:
        return "missed" if c.sla_breached_at else "met"
    if c.sla_due_at is None:
        return None
    due = as_utc(c.sla_due_at)
    if due < now:
        return "breached"
    if due < now + timedelta(hours=24):
        return "due_soon"
    return "on_track"


def _dept(c: Complaint) -> dict:
    d = DEPARTMENTS.get(c.department_code or "")
    return {"code": c.department_code, "name_en": d.name_en if d else c.department_code,
            "name_hi": d.name_hi if d else c.department_code}


def _iso(dt: datetime | None) -> str | None:
    return as_utc(dt).isoformat().replace("+00:00", "Z") if dt else None


def list_item(c: Complaint, names: Names, now: datetime) -> dict:
    assignee = names.users.get(c.primary_assignee_id or "")
    office = names.offices.get(c.office_id or -1)
    return {
        "id": c.id, "ticket_id": c.ticket_id, "ticket_id_spoken": ticket_id_spoken(c.ticket_id),
        "department": _dept(c),
        "subcategory": {"code": c.subcategory, "label_en": subcategory_label(c.department_code, c.subcategory),
                        "label_hi": subcategory_label(c.department_code, c.subcategory, "hi")},
        "summary": c.summary_en or c.description[:160],
        **names.geo(c),
        "location_text": c.location_text or c.location,
        "priority": c.priority, "status": c.status,
        "sla_due_at": _iso(c.sla_due_at), "sla_state": sla_state(c, now),
        "sla_hours_left": round((as_utc(c.sla_due_at) - now) / timedelta(hours=1), 1) if c.sla_due_at else None,
        "assignee": {"user_id": assignee.id, "name": assignee.name} if assignee else None,
        "office": {"id": office.id, "name_en": office.name_en, "level": office.level} if office else None,
        "routing_level": c.routing_level,
        "source": c.source or "web", "language": c.language_code or c.language,
        "caller_phone_masked": mask(c.caller_phone_last4),
        "created_at": _iso(c.created_at), "updated_at": _iso(c.updated_at),
        "age_hours": round((now - as_utc(c.created_at)) / timedelta(hours=1), 1),
        "simulated": True,
    }


def _order(sort: str):
    prio = case({"critical": 0, "high": 1, "medium": 2, "low": 3}, value=col(Complaint.priority), else_=4)
    if sort == "created_at":
        return [col(Complaint.created_at), col(Complaint.id)]
    if sort == "sla":
        is_open = case((col(Complaint.status).in_(OPEN_STATUSES), 0), else_=1)
        return [is_open, col(Complaint.sla_due_at).is_(None), col(Complaint.sla_due_at), prio, col(Complaint.created_at)]
    if sort == "-priority":
        return [prio, col(Complaint.created_at).desc()]
    if sort == "-updated_at":
        return [col(Complaint.updated_at).desc(), col(Complaint.id).desc()]
    return [col(Complaint.created_at).desc(), col(Complaint.id).desc()]


def list_complaints(session: Session, principal: Principal, f: Filters, *, sort: str, limit: int, offset: int) -> dict:
    now = utcnow()
    w = where_for(principal, f, now)
    total = session.exec(select(func.count()).select_from(Complaint).where(*w)).one()
    rows = list(session.exec(select(Complaint).where(*w).order_by(*_order(sort)).offset(offset).limit(limit)).all())
    names = Names.load(session, rows)
    return {"items": [list_item(c, names, now) for c in rows], "total": total, "limit": limit, "offset": offset,
            "sort": sort, "simulated": True}


def export_rows(session: Session, principal: Principal, f: Filters, limit: int = 5000) -> list[dict]:
    now = utcnow()
    rows = list(session.exec(select(Complaint).where(*where_for(principal, f, now))
                             .order_by(*_order("-created_at")).limit(limit)).all())
    names = Names.load(session, rows)
    out = []
    for c in rows:
        g = names.geo(c)
        a = names.users.get(c.primary_assignee_id or "")
        out.append({
            "ticket_id": c.ticket_id, "created_at_ist": as_utc(c.created_at).astimezone(IST).strftime("%Y-%m-%d %H:%M"),
            "department": c.department_code, "subcategory": c.subcategory or "", "priority": c.priority.value,
            "status": c.status.value, "sla_state": sla_state(c, now) or "",
            "sla_due_ist": as_utc(c.sla_due_at).astimezone(IST).strftime("%Y-%m-%d %H:%M") if c.sla_due_at else "",
            "state": g["state"]["name_en"] if g["state"] else "", "district": g["district"]["name_en"] if g["district"] else "",
            "area": g["area"]["name_en"] if g["area"] else "", "location": c.location_text or c.location,
            "summary": c.summary_en or c.description[:200], "assignee": a.name if a else "",
            "source": c.source or "web", "language": c.language_code or c.language.value,
            # Exports never include the citizen phone (doc 02 §3).
        })
    return out


# ------------------------------------------------------------------------------------------ detail
def _transitions(c: Complaint) -> list[str]:
    allowed = ALLOWED_TRANSITIONS[c.status]
    return [s.value for s in Status if s in allowed]


def timeline(session: Session, c: Complaint) -> list[dict]:
    items: list[dict] = []
    for e in session.exec(select(StatusEvent).where(StatusEvent.complaint_id == c.id)).all():
        items.append({"at": _iso(e.changed_at), "kind": "status" if e.old_status else "created",
                      "title": (f"Status {e.old_status.value} → {e.new_status.value}" if e.old_status
                                else "Complaint filed"),
                      "detail": e.note, "actor": e.changed_by, "citizen_visible": bool(e.citizen_visible),
                      "old_status": e.old_status, "new_status": e.new_status})
    for p in session.exec(select(PriorityEvent).where(PriorityEvent.complaint_id == c.id)).all():
        items.append({"at": _iso(p.changed_at), "kind": "priority",
                      "title": f"Priority {p.old_priority.value} → {p.new_priority.value}", "detail": p.reason,
                      "actor": p.changed_by})
    for n in session.exec(select(Note).where(Note.complaint_id == c.id)).all():
        items.append({"at": _iso(n.created_at), "kind": "note", "visibility": n.visibility,
                      "title": "Note for citizen" if n.visibility == "citizen" else "Internal note",
                      "detail": n.text, "actor": n.author_name})
    for a in session.exec(select(AssignmentEvent).where(AssignmentEvent.complaint_id == c.id)).all():
        verb = {"lead_changed": "Assigned (lead)", "added": "Added as support", "removed": "Removed"}.get(a.action, a.action)
        items.append({"at": _iso(a.created_at), "kind": "assignment", "title": f"{verb}: {a.user_name}",
                      "detail": a.reason, "actor": a.actor_name,
                      "action": a.action, "user_name": a.user_name, "reason": a.reason})
    for f in session.exec(select(CitizenFollowup).where(CitizenFollowup.complaint_id == c.id)).all():
        items.append({"at": _iso(f.created_at), "kind": "citizen_followup", "title": "Citizen added information",
                      "detail": f.text, "actor": "citizen", "source": f.source})
    for r in session.exec(select(CallRecord).where(CallRecord.complaint_id == c.id)).all():
        items.append({"at": _iso(r.received_at), "kind": "call", "title": f"Call ({r.kind}) · {r.status or 'unknown'}",
                      "detail": f"{r.duration_s or 0} s" + (f" · {r.sub_status}" if r.sub_status else ""),
                      "actor": "Voice line", "provider_call_id": r.provider_call_id, "simulated": r.simulated,
                      "call_kind": r.kind, "call_status": r.status, "sub_status": r.sub_status,
                      "duration_s": r.duration_s})
    for b in session.exec(select(CallBridge).where(CallBridge.complaint_id == c.id)).all():
        officer = session.get(AppUser, b.officer_user_id)
        detail = b.failure_reason or b.note or (f"{b.duration_s} s" if b.duration_s else None)
        items.append({"at": _iso(b.created_at), "kind": "officer_call",
                      "title": f"{officer.name if officer else 'Officer'} called the citizen · {b.status}",
                      "detail": detail, "actor": officer.name if officer else None, "call_bridge_id": b.id,
                      "bridge_status": b.status, "duration_s": b.duration_s, "failure_reason": b.failure_reason})
    for o in session.exec(select(NotificationOutbox).where(NotificationOutbox.complaint_id == c.id)).all():
        if o.audience == "officer":
            continue  # officer reminders show as follow-up attempts below
        label = "SMS to citizen" if o.channel == "sms" else "Update call to citizen"
        items.append({"at": _iso(o.created_at), "kind": "notification", "title": f"{label} · {o.status}",
                      "detail": o.last_error or o.text, "actor": "system", "channel": o.channel, "status": o.status,
                      "simulated": o.simulated})
    for at in session.exec(select(FollowUpAttempt).where(FollowUpAttempt.complaint_id == c.id)).all():
        task = session.get(FollowUpTask, at.task_id)
        items.append({"at": _iso(at.at), "kind": "followup",
                      "title": f"Reminder ({task.trigger if task else 'follow-up'}) → "
                               f"{at.target_name or at.level.replace('_', ' ')} by {at.channel} · {at.status}",
                      "detail": at.reason or at.outcome, "actor": "follow-up engine", "status": at.status,
                      "step": at.step, "level": at.level, "simulated": at.simulated,
                      # Structured fields so the UI can write a sentence instead of showing codes.
                      "trigger": task.trigger if task else None, "task_id": at.task_id, "channel": at.channel,
                      "target_name": at.target_name, "target_level": at.level, "outcome": at.outcome,
                      "reason": at.reason})
    if c.sla_breached_at:
        items.append({"at": _iso(c.sla_breached_at), "kind": "sla_breach", "title": "SLA breached",
                      "detail": "Resolution deadline passed", "actor": "system"})
    items.sort(key=lambda i: i["at"] or "")
    return items


def detail(session: Session, principal: Principal, c: Complaint) -> dict:
    now = utcnow()
    names = Names.load(session, [c])
    base = list_item(c, names, now)
    office = session.get(Office, c.office_id) if c.office_id else None
    assignees = []
    for a in session.exec(select(ComplaintAssignee).where(ComplaintAssignee.complaint_id == c.id,
                                                          col(ComplaintAssignee.active).is_(True))).all():
        u = session.get(AppUser, a.user_id)
        assignees.append({"user_id": a.user_id, "name": u.name if u else None, "designation": u.designation if u else None,
                          "role": a.role, "assigned_at": _iso(a.assigned_at), "reason": a.reason,
                          "assigned_by": a.assigned_by_kind})
    calls = session.exec(select(CallRecord).where(CallRecord.complaint_id == c.id)
                         .order_by(col(CallRecord.received_at))).all()
    earlier = 0
    if c.caller_phone_hash:
        earlier = session.exec(select(func.count()).select_from(Complaint).where(
            Complaint.caller_phone_hash == c.caller_phone_hash, Complaint.id != c.id)).one()
    tasks = session.exec(select(FollowUpTask).where(FollowUpTask.complaint_id == c.id)
                         .order_by(col(FollowUpTask.opened_at))).all()
    return {
        **base,
        "description_original": c.description,
        "summary_en": c.summary_en,
        "fields": c.fields or {},
        "urgency_flags": c.urgency_flags or [],
        "citizen_name": c.citizen_name,
        "landmark": c.landmark_text,
        "pincode": c.pincode,
        "ward": c.ward,
        "incident_at": _iso(c.incident_at),
        "office": ({"id": office.id, "name_en": office.name_en, "name_hi": office.name_hi, "level": office.level,
                    "phone": office.phone, "office_hours": office.office_hours} if office else None),
        "deadlines": {"ack_due_at": _iso(c.ack_due_at), "first_action_due_at": _iso(c.first_action_due_at),
                      "sla_due_at": _iso(c.sla_due_at), "sla_breached_at": _iso(c.sla_breached_at),
                      "acknowledged_at": _iso(c.acknowledged_at), "first_action_at": _iso(c.first_action_at),
                      "resolved_at": _iso(c.resolved_at)},
        "assignees": assignees,
        "can_call": bool(c.caller_phone_enc) and c.seed_key is None,
        "call_disabled_reason": (None if c.caller_phone_enc and c.seed_key is None else
                                 "No phone number on this complaint." if not c.caller_phone_enc else
                                 "Sample data with a made-up number: calling is disabled."),
        "earlier_complaints_from_caller": earlier,
        "transcripts": [{"provider_call_id": r.provider_call_id, "kind": r.kind, "at": _iso(r.received_at),
                         "duration_s": r.duration_s, "transcript": r.transcript_redacted,
                         "recording_available": bool(r.recording_url), "simulated": r.simulated} for r in calls],
        "followups": [{"id": t.id, "trigger": t.trigger, "status": t.status, "current_step": t.current_step,
                       "opened_at": _iso(t.opened_at), "next_step_at": _iso(t.next_step_at),
                       "closed_reason": t.closed_reason} for t in tasks],
        "allowed_transitions": _transitions(c),
        "timeline": timeline(session, c),
        "disclaimer": SIMULATED_DISCLAIMER,
    }


# ------------------------------------------------------------------------------------------ actions
def _citizen_phone(c: Complaint) -> str | None:
    if not c.caller_phone_enc:
        return None
    try:
        return decrypt_phone(c.caller_phone_enc)
    except PhoneDecryptError:
        log.error("Couldn't decrypt the caller phone of complaint %s", c.ticket_id, exc_info=True)
        return None


def notify_citizen(session: Session, c: Complaint, *, update_en: str, update_hi: str, now: datetime) -> None:
    """SMS (log-only) + a Citizen Update call through the voice platform. Each attempt is an outbox row with its real status."""
    phone = None if c.seed_key else _citizen_phone(c)
    dept = DEPARTMENTS.get(c.department_code or "")
    status_hi, status_en = status_spoken(c.status.value)
    text = f"Shikayat Saathi DEMO: {c.ticket_id} update - {update_en[:90]}. Asli vibhag ko nahi bheji gayi."
    sms = notifier.send_sms(session, complaint_id=c.id, audience="citizen", to_phone=phone, template="citizen_update",
                            text=text, who="this citizen" if not c.seed_key else "this sample complaint (made-up number)")
    local_hour = now.astimezone(IST).hour
    settings_window = (get_settings().call_window_start_hour_ist, get_settings().call_window_end_hour_ist)
    if not phone:
        reason = (sms.last_error or "No phone number on this complaint.")
        session.add(NotificationOutbox(complaint_id=c.id, audience="citizen", channel="citizen_update",
                                       template="citizen_update", text=update_en[:1000], status="not_sent",
                                       last_error=f"Update call not placed: {reason}"))
        return
    if not (settings_window[0] <= local_hour < settings_window[1]):
        session.add(NotificationOutbox(complaint_id=c.id, audience="citizen", channel="citizen_update",
                                       template="citizen_update", text=update_en[:1000], status="not_sent",
                                       last_error="Update call not placed: citizens are called only 09:00–20:00 IST. "
                                                  "Use 'Ask Saathi to call' in the morning."))
        return
    notification_id = uuid.uuid4().hex
    args = {"ticket_id": c.ticket_id, "ticket_id_spoken": ticket_id_spoken(c.ticket_id),
            "department_name_hi": dept.name_hi if dept else "", "status_spoken": status_hi,
            "last_update_spoken": update_hi, "next_step": "", "notification_id": notification_id,
            "citizen_language": "en" if (c.language_code or "") == "en" else "hi"}
    if not voice_provider.missing_settings("citizen_update"):
        args["action_token"] = notifier.new_action_token(session, purpose="citizen_response", complaint_id=c.id,  # type: ignore[arg-type]
                                                         object_id=notification_id, hours=48, now=now)
    notifier.place_voice(session, kind="citizen_update", complaint_id=c.id, audience="citizen", to_phone=phone,
                         name=c.citizen_name if c.citizen_name != "Not provided" else "Citizen", custom_args=args,
                         template="citizen_update", text=update_en[:1000], who="this citizen",
                         outbox_id=notification_id)
    log.info("Citizen update for %s recorded (status_en=%s)", c.ticket_id, status_en)


def change_status(session: Session, principal: Principal, c: Complaint, new: Status, note: str,
                  citizen_visible: bool | None) -> Complaint:
    if not can_transition(c.status, new):
        hint = ("Closed tickets can't be reopened. Ask the citizen to file a new complaint." if c.status == Status.CLOSED
                else f"From {c.status.value} you can move to: {', '.join(_transitions(c)) or 'nothing'}.")
        raise ConsoleError(409, f"Can't move {c.ticket_id} from {c.status.value} to {new.value}. {hint}")
    visible = citizen_visible if citizen_visible is not None else new in (Status.RESOLVED, Status.REJECTED)
    now = utcnow()
    reopened = c.status == Status.RESOLVED and new == Status.IN_PROGRESS
    updated = legacy.update_status(session, c.id, new, note=redact_sensitive(note)[0],  # type: ignore[arg-type]
                                   changed_by=principal.name[:50], actor_user_id=principal.user_id,
                                   actor_kind="user", citizen_visible=visible)
    if visible:
        hi, en = status_spoken(new.value)
        notify_citizen(session, updated, update_en=f"{en} {note}", update_hi=hi, now=now)
    if reopened:
        followups.open_event_task(session, updated, "reopened", now)
    session.commit()
    session.refresh(updated)
    return updated


def add_note(session: Session, principal: Principal, c: Complaint, text: str, visibility: str) -> Note:
    now = utcnow()
    note = Note(complaint_id=c.id, author_user_id=principal.user_id, author_name=principal.name,  # type: ignore[arg-type]
                visibility=visibility, text=redact_sensitive(text)[0], created_at=now)
    session.add(note)
    if visibility == "citizen":
        if c.first_action_at is None:
            c.first_action_at = now
        c.last_officer_update_at = now
        c.updated_at = now
        session.add(c)
        notify_citizen(session, c, update_en=note.text, update_hi=note.text, now=now)
    followups.recheck_complaint(session, c, now, reason=f"{visibility} note added")
    session.commit()
    session.refresh(note)
    return note


def can_manage_assignments(session: Session, principal: Principal, c: Complaint) -> bool:
    if principal.is_super_admin or (principal.role == "dept_admin" and principal.covers(c)):
        return True
    office = session.get(Office, c.office_id) if c.office_id else None
    return bool(office and principal.user_id and office.head_user_id == principal.user_id)


def assign(session: Session, principal: Principal, c: Complaint, user_id: str, role: str, reason: str) -> None:
    if not can_manage_assignments(session, principal, c):
        raise ConsoleError(403, f"Only the office head or a department admin can change who works on {c.ticket_id}. "
                                "Use 'This isn't mine' to send it back to your office head.")
    user = session.get(AppUser, user_id)
    if user is None or user.status != "active":
        raise ConsoleError(422, f"No active officer with id {user_id}. Pick someone from the officer list.")
    target = principal_for(session, user)
    if not target.covers(c):
        district = session.get(GeoDistrict, c.district_code) if c.district_code else None
        raise ConsoleError(422, f"{user.name} doesn't cover {c.ticket_id} ({c.department_code}, "
                                f"{district.name_en if district else 'unmapped location'}), so they can't be assigned. "
                                "Pick an officer of that department and area.")
    now = utcnow()
    add_assignee(session, c, user, role, reason=reason, by_kind="user", actor_user_id=principal.user_id,
                 actor_name=principal.name, at=now)
    c.updated_at = now
    session.add(c)
    notifier.send_sms(session, complaint_id=c.id, audience="officer", to_phone=user_phone(user),
                      template="officer_assigned", target_user_id=user.id, who=f"officer {user.name}",
                      text=f"Shikayat Saathi DEMO: {c.ticket_id} is assigned to you ({role}). Open it in the console.")
    session.flush()
    followups.recheck_complaint(session, c, now, reason="assignment changed")
    session.commit()


def unassign(session: Session, principal: Principal, c: Complaint, user_id: str, reason: str) -> None:
    if not can_manage_assignments(session, principal, c):
        raise ConsoleError(403, f"Only the office head or a department admin can change who works on {c.ticket_id}.")
    row = session.exec(select(ComplaintAssignee).where(ComplaintAssignee.complaint_id == c.id,
                                                       ComplaintAssignee.user_id == user_id,
                                                       col(ComplaintAssignee.active).is_(True))).first()
    if row is None:
        raise ConsoleError(404, f"That officer is not assigned to {c.ticket_id}.")
    row.active = False
    session.add(row)
    user = session.get(AppUser, user_id)
    if c.primary_assignee_id == user_id:
        c.primary_assignee_id = None
        session.add(c)
    session.add(AssignmentEvent(complaint_id=c.id, user_id=user_id, user_name=user.name if user else None,  # type: ignore[arg-type]
                                action="removed", role=row.role, reason=reason, actor_user_id=principal.user_id,
                                actor_name=principal.name, created_at=utcnow()))
    session.commit()


def user_phone(user: AppUser) -> str | None:
    if not user.phone_enc:
        return None
    try:
        return decrypt_phone(user.phone_enc)
    except PhoneDecryptError:
        log.error("Couldn't decrypt phone of user %s", user.id, exc_info=True)
        return None


def assignable_officers(session: Session, principal: Principal, c: Complaint) -> list[dict]:
    """Officers who cover this complaint, with their open load (for the reassign picker)."""
    users = session.exec(select(AppUser).where(AppUser.status == "active",
                                               col(AppUser.role).in_(("officer", "dept_admin")))).all()
    out = []
    covering = [u for u in users if principal_for(session, u).covers(c)]
    load = open_load(session, [u.id for u in covering])
    for u in covering:
        out.append({"user_id": u.id, "name": u.name, "designation": u.designation, "role": u.role,
                    "office_id": u.office_id, "open_load": load.get(u.id, 0), "can_sign_in": bool(u.password_hash)})
    out.sort(key=lambda x: (x["open_load"], x["name"]))
    return out


def change_priority(session: Session, principal: Principal, c: Complaint, priority: Priority, reason: str) -> Complaint:
    updated = legacy.update_priority(session, c.id, priority, reason=reason, changed_by=principal.name[:50])  # type: ignore[arg-type]
    return updated
