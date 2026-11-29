"""One place that creates a complaint row with the national-console fields: department, geography, routing,
SLA deadlines, encrypted caller phone and auto-assignment. Used by the web form, the web conversation,
the voice tools and the demo seeder. Does not commit (callers commit)."""

import logging
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select

from app.console_models import CallRecord, GeoState
from app.domain import IST, Category, Language, Priority, PrioritySource, Status, as_utc, utcnow
from app.engine.safety import redact_sensitive
from app.models import Complaint, StatusEvent
from app.national.departments import DEPARTMENTS
from app.phone import protect
from app.services import routing
from app.services.priority import CYBER_FRAUD_URGENT_WINDOW, compute_priority, is_safety_hazard
from app.services.tickets import next_ticket_id

log = logging.getLogger(__name__)

_TICKET_RETRIES = 5
_SUFFIX_ALPHABET = "ABCDEFGHJKMNPQRSTVWXYZ23456789"
NOT_PROVIDED = "Not provided"

CRITICAL_FLAGS = {"hazard", "live_wire", "danger_to_life", "emergency", "violence", "medical_emergency",
                  "child_at_risk", "woman_in_distress", "many_sick"}


def national_ticket_id(state_iso: str | None, at: datetime) -> str:
    suffix = "".join(secrets.choice(_SUFFIX_ALPHABET) for _ in range(6))
    return f"SS-{state_iso or 'IN'}-{at.astimezone(IST):%y%m%d}-{suffix}"


def department_priority(department: str, subcategory: str | None, description: str, incident_at: datetime | None,
                        flags: list[str] | None, reported_at: datetime) -> Priority:
    flags_set = set(flags or [])
    if is_safety_hazard(description, subcategory) or flags_set & CRITICAL_FLAGS:
        return Priority.CRITICAL
    dept = DEPARTMENTS[department]
    sub = dept.sub_by_code.get(subcategory or "")
    if department == "cyber_fraud":
        if sub and sub.priority is Priority.CRITICAL:
            return Priority.CRITICAL
        if "money_lost_recent" in flags_set or incident_at is None:
            return Priority.HIGH
        return Priority.HIGH if reported_at - as_utc(incident_at) <= CYBER_FRAUD_URGENT_WINDOW else Priority.MEDIUM
    if sub and sub.priority is not None:
        return sub.priority
    if department == "consumer":
        return Priority.LOW
    return Priority.MEDIUM


@dataclass
class Intake:
    department_code: str
    description: str
    citizen_name: str | None = None
    subcategory: str | None = None
    summary_en: str | None = None
    phone: str | None = None  # normalised plaintext; encrypted before storage
    location_text: str | None = None
    ward: str | None = None
    landmark: str | None = None
    pincode: str | None = None
    state_code: int | None = None
    district_code: int | None = None
    area_code: int | None = None
    language: Language = Language.EN
    language_code: str | None = None
    incident_at: datetime | None = None
    source: str = "web"
    fields: dict[str, Any] | None = None
    urgency_flags: list[str] | None = None
    provider_call_id: str | None = None
    idempotency_key: str | None = None
    idempotency_hash: str | None = None
    category: Category | None = None  # legacy column; derived from the department when None
    legacy_priority_rules: bool = False  # web path: keep the original compute_priority rules exactly


def _redact(text: str | None) -> str | None:
    return redact_sensitive(text)[0] if text else text


def _redact_fields(fields: dict[str, Any] | None) -> dict[str, Any] | None:
    if not fields:
        return fields
    return {k: (_redact(v) if isinstance(v, str) else v) for k, v in fields.items()}


def create_record(session: Session, data: Intake, *, created_at: datetime | None = None, seed_key: str | None = None,
                  created_by: str = "citizen", conversation_id: str | None = None, national_ticket: bool = False,
                  status_note: str = "Simulated complaint created", auto_assign: bool = True) -> Complaint:
    created = as_utc(created_at) if created_at else utcnow()
    dept = DEPARTMENTS.get(data.department_code) or DEPARTMENTS["general"]
    category = data.category or dept.legacy_category
    description = _redact(data.description) or ""
    if data.legacy_priority_rules:
        priority = compute_priority(category, description, data.subcategory, data.incident_at, reported_at=created)
    else:
        priority = department_priority(dept.code, data.subcategory, description, data.incident_at,
                                       data.urgency_flags, created)
    office, level = routing.resolve_office(session, dept.code, data.state_code, data.district_code, data.area_code)
    deadlines = routing.compute_deadlines(dept.code, data.subcategory, priority.value, created, office)
    phone = protect(data.phone) if data.phone else None
    state_iso = None
    if national_ticket and data.state_code is not None:
        st = session.get(GeoState, data.state_code)
        state_iso = st.iso_code if st else None
    location = (data.location_text or "").strip() or NOT_PROVIDED

    for attempt in range(_TICKET_RETRIES):
        ticket = national_ticket_id(state_iso, created) if national_ticket else next_ticket_id(session, created)
        complaint = Complaint(
            ticket_id=ticket, category=category, subcategory=data.subcategory, description=description[:2000],
            citizen_name=(data.citizen_name or NOT_PROVIDED)[:100], phone=None, location=location[:200],
            ward=data.ward, language=data.language, priority=priority, priority_source=PrioritySource.RULES,
            status=Status.NEW, incident_at=data.incident_at, seed_key=seed_key, conversation_id=conversation_id,
            created_at=created, updated_at=created,
            department_code=dept.code, state_code=data.state_code, district_code=data.district_code,
            area_code=data.area_code, pincode=data.pincode, location_text=data.location_text or None,
            landmark_text=data.landmark, office_id=office.id if office else None, routing_level=level,
            ack_due_at=deadlines.ack_due_at, first_action_due_at=deadlines.first_action_due_at,
            sla_due_at=deadlines.sla_due_at, source=data.source,
            language_code=data.language_code or data.language.value, provider_call_id=data.provider_call_id,
            idempotency_key=data.idempotency_key, idempotency_hash=data.idempotency_hash,
            caller_phone_enc=phone.enc if phone else None, caller_phone_hash=phone.hash if phone else None,
            caller_phone_last4=phone.last4 if phone else None, summary_en=_redact(data.summary_en),
            fields=_redact_fields(data.fields), urgency_flags=data.urgency_flags,
        )
        session.add(complaint)
        try:
            session.flush()
        except IntegrityError:
            session.rollback()
            if attempt == _TICKET_RETRIES - 1:
                raise
            continue
        break
    session.add(StatusEvent(complaint_id=complaint.id, old_status=None, new_status=Status.NEW,  # type: ignore[arg-type]
                            note=status_note, changed_at=created, changed_by=created_by,
                            actor_kind="citizen" if created_by in ("citizen", "conversation", "voice") else "system"))
    if auto_assign:
        routing.auto_assign(session, complaint, office, created)
    if data.provider_call_id:
        for rec in session.exec(select(CallRecord).where(
                CallRecord.provider_call_id == data.provider_call_id, col(CallRecord.complaint_id).is_(None))).all():
            rec.complaint_id = complaint.id
            session.add(rec)
    session.flush()
    return complaint


def set_status_timestamps(complaint: Complaint, new_status: Status, at: datetime, *, by_officer: bool) -> None:
    """Lifecycle columns used by SLA, follow-ups and the dashboard KPIs."""
    if new_status == Status.ACKNOWLEDGED and complaint.acknowledged_at is None:
        complaint.acknowledged_at = at
    if new_status in (Status.IN_PROGRESS, Status.ESCALATED, Status.RESOLVED, Status.REJECTED):
        if complaint.acknowledged_at is None:
            complaint.acknowledged_at = at
        if complaint.first_action_at is None:
            complaint.first_action_at = at
    if new_status == Status.RESOLVED:
        complaint.resolved_at = at
    if new_status in (Status.RESOLVED, Status.REJECTED) and complaint.terminal_at is None:
        complaint.terminal_at = at
    if new_status == Status.IN_PROGRESS and complaint.terminal_at is not None and complaint.status == Status.RESOLVED:
        complaint.terminal_at = None  # reopened
        complaint.resolved_at = None
    if by_officer:
        complaint.last_officer_update_at = at


def resolve_hours_left(complaint: Complaint, now: datetime) -> float | None:
    if complaint.sla_due_at is None:
        return None
    return (as_utc(complaint.sla_due_at) - now) / timedelta(hours=1)
