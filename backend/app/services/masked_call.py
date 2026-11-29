"""Masked calling officer ↔ citizen through the voice platform (doc 02 §5.3): outbound call to the officer with the
Officer Connect agent, which transfers to {{citizen_number}}. The citizen number only goes to the voice platform inside
custom_args_values; it is never returned, logged or stored in plain text."""

import logging
import uuid
from datetime import datetime, time, timedelta

from sqlmodel import Session, col, func, select

from app.config import get_settings
from app.console_models import AppUser, CallBridge, ComplaintAssignee, Office
from app.domain import IST, Status, as_utc, utcnow
from app.models import Complaint
from app.national.spoken import ticket_id_spoken
from app.phone import PhoneDecryptError, decrypt_phone
from app.services import notifier, voice_provider

log = logging.getLogger(__name__)

ACTIVE_STATUSES = ("requested", "dialing_officer", "dialing_citizen", "connected")


class CallCheckError(Exception):
    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code, self.message = status_code, message


def _now() -> datetime:
    return utcnow()


def _ist(dt: datetime) -> str:
    return as_utc(dt).astimezone(IST).strftime("%H:%M IST")


def is_assignee_or_head(session: Session, user_id: str, c: Complaint) -> bool:
    row = session.exec(select(ComplaintAssignee).where(
        ComplaintAssignee.complaint_id == c.id, ComplaintAssignee.user_id == user_id,
        col(ComplaintAssignee.active).is_(True))).first()
    if row is not None:
        return True
    office = session.get(Office, c.office_id) if c.office_id else None
    return bool(office and office.head_user_id == user_id)


def _decrypt(token: str | None, what: str) -> str | None:
    if not token:
        return None
    try:
        return decrypt_phone(token)
    except PhoneDecryptError:
        log.error("Couldn't decrypt %s phone for a masked call", what, exc_info=True)
        return None


def check(session: Session, officer: AppUser, c: Complaint, now: datetime) -> tuple[str, str]:
    """All pre-call checks. Returns (officer_phone, citizen_phone) or raises CallCheckError."""
    s = get_settings()
    if c.status == Status.CLOSED and as_utc(c.updated_at) < now - timedelta(days=7):
        raise CallCheckError(409, f"{c.ticket_id} was closed more than 7 days ago, so the citizen can't be called. "
                                  "Ask the citizen to file a new complaint if the problem is back.")
    local = now.astimezone(IST)
    if not (s.call_window_start_hour_ist <= local.hour < s.call_window_end_hour_ist):
        raise CallCheckError(422, f"Calls to citizens are allowed {s.call_window_start_hour_ist:02d}:00–"
                                  f"{s.call_window_end_hour_ist:02d}:00 IST. Try again after "
                                  f"{s.call_window_start_hour_ist:02d}:00 IST, or add a citizen-visible note instead.")
    if c.seed_key:
        raise CallCheckError(422, f"{c.ticket_id} is sample demo data with a made-up phone number, so calling is "
                                  "disabled. File a real test complaint from your own phone to try calling.")
    citizen = _decrypt(c.caller_phone_enc, "citizen")
    if not citizen:
        raise CallCheckError(422, f"{c.ticket_id} has no citizen phone number, so it can't be called. "
                                  "Add a citizen-visible note instead.")
    officer_phone = _decrypt(officer.phone_enc, "officer")
    if not officer_phone:
        raise CallCheckError(422, "Add your mobile number in your profile (PUT /api/auth/me/phone) to use calling: "
                                  "we ring your phone first.")
    active = session.exec(select(CallBridge).where(
        CallBridge.officer_user_id == officer.id, col(CallBridge.status).in_(ACTIVE_STATUSES),
        col(CallBridge.created_at) >= now - timedelta(hours=1))).first()
    if active:
        raise CallCheckError(409, f"You already have a call in progress (started {_ist(active.created_at)}). "
                                  "Finish it, or wait a few minutes for it to time out.")
    day0 = datetime.combine(local.date(), time.min, tzinfo=IST).astimezone(now.tzinfo)
    counted = col(CallBridge.status).not_in(("not_sent",))
    per_complaint = session.exec(select(func.count()).select_from(CallBridge).where(
        CallBridge.complaint_id == c.id, col(CallBridge.created_at) >= day0, counted)).one()
    if per_complaint >= s.calls_per_complaint_per_day:
        raise CallCheckError(429, f"{s.calls_per_complaint_per_day} calls to this citizen today already "
                                  f"for {c.ticket_id}; the next is allowed tomorrow. Add a citizen-visible note instead.")
    per_officer = session.exec(select(func.count()).select_from(CallBridge).where(
        CallBridge.officer_user_id == officer.id, col(CallBridge.created_at) >= day0, counted)).one()
    if per_officer >= s.calls_per_officer_per_day:
        raise CallCheckError(429, f"You have placed {s.calls_per_officer_per_day} citizen calls today, the daily "
                                  "limit. Try again tomorrow.")
    return officer_phone, citizen


def start_bridge(session: Session, officer: AppUser, c: Complaint, *, reason: str | None,
                 direction: str = "officer_to_citizen", now: datetime | None = None) -> CallBridge:
    now = now or _now()
    officer_phone, citizen_phone = check(session, officer, c, now)
    bridge = CallBridge(id=uuid.uuid4().hex, complaint_id=c.id, officer_user_id=officer.id, status="requested",  # type: ignore[arg-type]
                        direction=direction, reason=reason, created_at=now)
    session.add(bridge)
    session.flush()
    args = {
        "call_bridge_id": bridge.id, "ticket_id": c.ticket_id, "ticket_id_spoken": ticket_id_spoken(c.ticket_id),
        "complaint_brief_hi": (c.summary_en or c.description)[:160],
        "citizen_name": c.citizen_name if c.citizen_name != "Not provided" else "नागरिक",
        "citizen_number": citizen_phone,
    }
    if not voice_provider.missing_settings("officer_connect"):
        args["action_token"] = notifier.new_action_token(session, purpose="bridge_outcome", complaint_id=c.id,  # type: ignore[arg-type]
                                                         object_id=bridge.id, user_id=officer.id, hours=2, now=now)
    row = notifier.place_voice(session, kind="officer_connect", complaint_id=c.id, audience="officer",
                               to_phone=officer_phone, name=officer.name, custom_args=args, template="officer_connect",
                               text=f"Masked call for {c.ticket_id}", target_user_id=officer.id,
                               who=f"officer {officer.name}")
    bridge.outbox_id = row.id
    if row.status == "sent":
        bridge.status, bridge.provider_bridge_id = "dialing_officer", row.provider_call_id
    else:
        bridge.status = "not_sent" if row.status == "not_sent" else "failed"
        bridge.failure_reason = row.last_error
    session.add(bridge)
    session.commit()
    session.refresh(bridge)
    log.info("Masked call bridge %s for %s by officer %s: %s", bridge.id, c.ticket_id, officer.id, bridge.status)
    return bridge
