"""Backfill national-console columns on existing complaints (idempotent; doc 02 §1.6 step 3).

- department_code from category, location_text from location, source = web
- geography from the free-text location (only when the match is unambiguous; otherwise left NULL =
  "Unmapped", visible to super admin only)
- routing, deadlines, lifecycle timestamps from the status history, auto-assignment
- plaintext `phone` → encrypted + hash + last 4, then the plaintext column is cleared
- scope repair: an assignee who can't open the complaint (area officer outside his areas, from before
  auto-assignment checked scope) is removed and the complaint re-assigned (routing.repair_out_of_scope_assignments)
"""

import logging

from sqlmodel import Session, col, or_, select

from app.console_models import Office
from app.domain import Status, as_utc
from app.models import Complaint, StatusEvent
from app.national.departments import CATEGORY_TO_DEPARTMENT
from app.phone import PhoneFormatError, protect
from app.services import geo, intake, routing

log = logging.getLogger(__name__)


def backfill(session: Session) -> dict[str, int]:
    counts = {"departments": 0, "geo": 0, "phones": 0, "assigned": 0}
    rows = session.exec(select(Complaint).where(or_(
        col(Complaint.department_code).is_(None), col(Complaint.phone).is_not(None)))).all()
    for c in rows:
        if c.phone:
            try:
                p = protect(c.phone)
            except PhoneFormatError:
                log.warning("Complaint %s has an unparseable legacy phone; clearing it without encrypting", c.ticket_id)
            else:
                c.caller_phone_enc, c.caller_phone_hash, c.caller_phone_last4 = p.enc, p.hash, p.last4
                counts["phones"] += 1
            c.phone = None
        if c.department_code is None:
            counts["departments"] += 1
            c.department_code = CATEGORY_TO_DEPARTMENT[c.category.value]
            c.location_text = c.location_text or c.location
            c.source = c.source or "web"
            c.language_code = c.language_code or c.language.value
            if c.state_code is None:
                c.state_code, c.district_code, c.area_code = geo.best_codes(
                    session, " ".join(p for p in (c.location, c.ward) if p))
                counts["geo"] += 1 if c.state_code else 0
            office, level = routing.resolve_office(session, c.department_code, c.state_code, c.district_code,
                                                   c.area_code)
            c.office_id, c.routing_level = (office.id if office else None), level
            d = routing.compute_deadlines(c.department_code, c.subcategory, c.priority.value, c.created_at, office)
            c.ack_due_at, c.first_action_due_at, c.sla_due_at = d.ack_due_at, d.first_action_due_at, d.sla_due_at
            for e in session.exec(select(StatusEvent).where(StatusEvent.complaint_id == c.id)
                                  .order_by(col(StatusEvent.changed_at), col(StatusEvent.id))).all():
                if e.old_status is not None:
                    intake.set_status_timestamps(c, e.new_status, as_utc(e.changed_at), by_officer=True)
            if c.status == Status.CLOSED and c.terminal_at is None:
                c.terminal_at = c.updated_at
            session.add(c)
            session.flush()
            if office is not None and c.primary_assignee_id is None:
                routing.auto_assign(session, c, session.get(Office, office.id), as_utc(c.created_at))
                counts["assigned"] += 1 if c.primary_assignee_id else 0
        session.add(c)
    session.flush()
    repaired = routing.repair_out_of_scope_assignments(session)
    counts["assignments_repaired"] = repaired["removed"]
    session.commit()
    log.info("Backfill: %s (scope repair: %s)", counts, repaired)
    return counts
