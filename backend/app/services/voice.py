"""Voice-tool logic for the voice agents (doc 02 §4.2, doc 05 §5 and §9).

Errors are VoiceError: {"error": {"code", "message", "message_hi", ...}} with the right status code.
`message_hi` is safe for the agent to speak.
"""

import hashlib
import json
import logging
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from sqlmodel import Session, col, select

from app.console_models import AppUser, CallBridge, CitizenFollowup, ComplaintAssignee, FollowUpAttempt, Note, NotificationOutbox, Office
from app.domain import Language, Status, as_utc, can_transition, utcnow
from app.engine.safety import redact_sensitive
from app.models import Complaint
from app.national.departments import DEPARTMENTS, TERMINAL_STATUSES, required_fields_for
from app.national.spoken import due_spoken, status_spoken, ticket_id_spoken, ticket_suffix
from app.phone import PhoneFormatError, normalize_phone, phone_hash
from app.services import complaints as legacy
from app.services import followups, geo, intake, masked_call, notifier
from app.services.console import user_phone

log = logging.getLogger(__name__)

TOKEN_EXPIRED_HI = "Yeh link purana ho gaya hai, kripya console par update karein."
TRY_AGAIN_HI = "माफ़ कीजिए, अभी दर्ज नहीं हो पाया। कृपया एक बार फिर कोशिश करें।"


@dataclass
class VoiceError(Exception):
    status_code: int
    code: str
    message: str
    message_hi: str
    extra: dict[str, Any] = field(default_factory=dict)

    def body(self) -> dict:
        return {"error": {"code": self.code, "message": self.message, "message_hi": self.message_hi, **self.extra}}


def _phone(value: str | None) -> str:
    if not value:
        raise VoiceError(422, "validation_error", "caller_phone is required (fill it from call_data.from_number).",
                         "कॉल करने वाले का नंबर नहीं मिला। कृपया दोबारा कोशिश करें।", {"fields": ["caller_phone"]})
    try:
        return normalize_phone(value)
    except PhoneFormatError as exc:
        raise VoiceError(422, "validation_error", f"caller_phone {exc}.", "फ़ोन नंबर सही नहीं लगा।",
                         {"fields": ["caller_phone"]}) from exc


def _language(code: str | None) -> tuple[Language, str]:
    c = (code or "hi").strip().lower()[:12] or "hi"
    if c.startswith("en"):
        return Language.EN, "en"
    if c in ("hinglish", "hi-en", "hi_en"):
        return Language.HINGLISH, "hinglish"
    if c.startswith("hi"):
        return Language.HI, "hi"
    return Language.HI, c  # other Indic languages: stored as given, legacy column = hi


# ------------------------------------------------------------------------------------------ resolve_location
def resolve_location(session: Session, spoken_text: str, pincode: str | None = None) -> dict:
    cands = geo.resolve(session, spoken_text, pincode=pincode)
    return {"candidates": [c.to_dict() for c in cands[:3]], "needs_clarification": geo.needs_clarification(cands),
            "question_hi": None if cands else "आप किस शहर या ज़िले से बोल रहे हैं?"}


# ------------------------------------------------------------------------------------------ create_complaint
def _office_dict(office: Office | None) -> dict | None:
    if office is None:
        return None
    return {"name": office.name_en, "name_hi": office.name_hi, "phone": office.phone, "address": office.address_en,
            "office_hours": office.office_hours, "level": office.level}


def _receipt_sms(c: Complaint, dept_short: str, place: str, office: Office | None, days: int) -> str:
    office_txt = f" Office: {office.name_en}." if office else ""
    return (f"Shikayat Saathi DEMO: {c.ticket_id} {dept_short}, {place}.{office_txt} {days} din me call karenge. "
            "Asli vibhag ko nahi bheji gayi.")[:300]


def create_response(session: Session, c: Complaint) -> dict:
    dept = DEPARTMENTS.get(c.department_code or "") or DEPARTMENTS["general"]
    office = session.get(Office, c.office_id) if c.office_id else None
    due_hi, due_en = due_spoken(c.sla_due_at)
    receipt = session.exec(select(NotificationOutbox).where(
        NotificationOutbox.complaint_id == c.id, NotificationOutbox.template == "receipt")).first()
    office_hi = office.name_hi if office else "राज्य शिकायत प्रकोष्ठ"
    spoken_hi = (f"आपकी शिकायत दर्ज हो गई है, नंबर {ticket_id_spoken(c.ticket_id)}। यह डेमो है, असली विभाग को नहीं "
                 f"भेजी गई। असली में यह {office_hi} को जाती।" + (f" इसे {due_hi} हल होना चाहिए।" if due_hi else ""))
    spoken_en = (f"Your complaint is registered, number {ticket_id_spoken(c.ticket_id)}. This is a demo; it was not "
                 f"sent to any real department. It would go to {office.name_en if office else 'the state grievance cell'}"
                 + (f", due {due_en}." if due_en else "."))
    return {
        "ticket_id": c.ticket_id,
        "ticket_id_spoken": ticket_id_spoken(c.ticket_id),
        "department": dept.code,
        "department_office": _office_dict(office),
        "routing_level": c.routing_level,
        "priority": c.priority.value,
        "sla_due_at": c.sla_due_at and as_utc(c.sla_due_at).isoformat().replace("+00:00", "Z"),
        "sla_due_spoken_hi": due_hi,
        "sla_due_spoken_en": due_en,
        "next_steps_hi": (office.next_steps_hi if office and office.next_steps_hi else dept.next_steps_hi),
        "next_steps_en": (office.next_steps_en if office and office.next_steps_en else dept.next_steps_en),
        "sms_text": receipt.text if receipt else None,
        # Honest: there is no SMS provider, so the receipt is recorded but not sent.
        "sms_sent": bool(receipt and receipt.status == "sent"),
        "sms_status": receipt.status if receipt else "not_sent",
        "call_1930_now": dept.code == "cyber_fraud" and (
            "money_lost_recent" in (c.urgency_flags or []) or c.priority.value in ("high", "critical")),
        "spoken_hi": spoken_hi,
        "spoken_en": spoken_en,
        "simulated": True,
    }


def _body_hash(body: dict) -> str:
    keep = {k: v for k, v in body.items() if k not in ("idempotency_key", "complaint_index")}
    return hashlib.sha256(json.dumps(keep, sort_keys=True, default=str, ensure_ascii=False).encode()).hexdigest()


def create_complaint(session: Session, body: dict) -> tuple[int, dict]:
    dept_code = (body.get("department") or "").strip().lower()
    dept = DEPARTMENTS.get(dept_code)
    if dept is None:
        raise VoiceError(422, "unknown_department", f"department '{dept_code}' is not one of: {', '.join(DEPARTMENTS)}.",
                         "विभाग समझ नहीं आया।", {"fields": ["department"]})
    sub = (body.get("subcategory") or "").strip().lower() or None
    if sub and sub not in dept.sub_by_code:
        raise VoiceError(422, "unknown_subcategory",
                         f"subcategory '{sub}' is not valid for {dept_code}. Use one of: {', '.join(dept.sub_by_code)}.",
                         "शिकायत का प्रकार समझ नहीं आया, कृपया एक बार और बताइए।", {"fields": ["subcategory"]})
    description = (body.get("description") or "").strip()
    if len(description) < 3:
        raise VoiceError(422, "validation_error", "description is required: the caller's problem in their words.",
                         "कृपया अपनी परेशानी थोड़ा और बताइए।", {"fields": ["description"]})
    phone = _phone(body.get("caller_phone"))
    fields_in = body.get("fields") or {}
    missing = [f for f in required_fields_for(dept_code, sub) if not str(fields_in.get(f) or "").strip()]
    if missing:
        raise VoiceError(422, "missing_fields", f"Missing required field(s) for {dept_code}: {', '.join(missing)}.",
                         "कुछ ज़रूरी जानकारी बाकी है, वह पूछिए।", {"missing_fields": missing, "fields": missing})

    key = body.get("idempotency_key")
    if not key and body.get("provider_call_id") and body.get("complaint_index") is not None:
        key = f"{body['provider_call_id']}:{body['complaint_index']}"
    digest = _body_hash(body)
    if key:
        existing = session.exec(select(Complaint).where(Complaint.idempotency_key == key)).first()
        if existing is not None:
            if existing.idempotency_hash == digest:
                return 200, create_response(session, existing)
            raise VoiceError(409, "idempotency_conflict",
                             f"This idempotency key was already used for a different complaint ({existing.ticket_id}). "
                             "Use a new complaint_index for a new complaint.",
                             "यह शिकायत पहले ही दर्ज हो चुकी है। नई शिकायत के लिए नया नंबर दीजिए।",
                             {"ticket_id": existing.ticket_id})

    state, district, area = body.get("state_code"), body.get("district_code"), body.get("area_code")
    location_text = (body.get("location_text") or "").strip() or None
    try:
        state, district, area = geo.complete_codes(session, state, district, area)
    except geo.GeoCodeError as exc:
        log.info("create_complaint: %s; falling back to location_text", exc.message)
        state = district = area = None
    if (district is None or area is None) and location_text:
        # Best effort: refine from what the caller said, as long as it agrees with the codes we were given.
        s2, d2, a2 = geo.best_codes(session, f"{location_text} {body.get('pincode') or ''}")
        if s2 is not None and (state is None or s2 == state) and (district is None or d2 == district):
            state, district, area = s2, d2 if d2 is not None else district, a2 if a2 is not None else area
    lang, lang_code = _language(body.get("language"))
    incident_at = body.get("incident_at")
    if incident_at and as_utc(incident_at) > utcnow() + timedelta(minutes=5):
        incident_at = None  # the LLM guessed a future time; don't let it drive priority
    c = intake.create_record(session, intake.Intake(
        department_code=dept_code, subcategory=sub, description=description, summary_en=body.get("summary_en"),
        citizen_name=body.get("citizen_name"), phone=phone, location_text=location_text,
        landmark=body.get("landmark"), pincode=body.get("pincode"), state_code=state, district_code=district,
        area_code=area, language=lang, language_code=lang_code, incident_at=incident_at, source="voice",
        fields=fields_in or None, urgency_flags=body.get("urgency_flags") or None,
        provider_call_id=body.get("provider_call_id"), idempotency_key=key, idempotency_hash=digest,
    ), created_by="voice", national_ticket=True, status_note="Simulated complaint filed by voice")
    office = session.get(Office, c.office_id) if c.office_id else None
    names = geo.names_for(session, state, district, area)
    place = ", ".join(n["name_en"] for n in (names["area"], names["district"]) if n) or (location_text or "")[:40]
    notifier.send_sms(session, complaint_id=c.id, audience="citizen", to_phone=phone, template="receipt",
                      text=_receipt_sms(c, dept.short_hinglish, place, office, dept.callback_days), who="the caller")
    session.commit()
    session.refresh(c)
    log.info("Voice complaint %s created dept=%s routing=%s call=%s", c.ticket_id, dept_code, c.routing_level,
             c.provider_call_id)
    return 201, create_response(session, c)


# ------------------------------------------------------------------------------------------ status / follow-up
def _latest_citizen_note(session: Session, c: Complaint) -> str | None:
    n = session.exec(select(Note).where(Note.complaint_id == c.id, Note.visibility == "citizen")
                     .order_by(col(Note.created_at).desc())).first()
    return n.text if n else None


def _match_ticket(c: Complaint, ref: str) -> bool:
    r = "".join(ch for ch in ref.upper() if ch.isalnum())
    full = "".join(ch for ch in c.ticket_id.upper() if ch.isalnum())
    return bool(r) and (r == full or (len(r) >= 4 and full.endswith(r)) or r == ticket_suffix(c.ticket_id))


def get_complaint_status(session: Session, caller_phone: str | None, ticket_id: str | None) -> dict:
    phone = _phone(caller_phone)
    rows = session.exec(select(Complaint).where(Complaint.caller_phone_hash == phone_hash(phone))
                        .order_by(col(Complaint.created_at).desc())).all()
    if ticket_id and ticket_id.strip():
        rows = [c for c in rows if _match_ticket(c, ticket_id)]  # someone else's ticket = same as not found
    open_ = [c for c in rows if c.status not in TERMINAL_STATUSES][:5]
    closed = [c for c in rows if c.status in TERMINAL_STATUSES][:2]
    items = []
    for c in open_ + closed:
        dept = DEPARTMENTS.get(c.department_code or "")
        hi, en = status_spoken(c.status.value)
        note = _latest_citizen_note(session, c)
        due_hi, _ = due_spoken(c.sla_due_at) if c.status not in TERMINAL_STATUSES else (None, None)
        items.append({"ticket_id": c.ticket_id, "ticket_id_spoken": ticket_id_spoken(c.ticket_id),
                      "department": c.department_code, "department_name_hi": dept.name_hi if dept else None,
                      "status": c.status.value, "last_update_spoken": hi + (f" अधिकारी का संदेश: {note}" if note else ""),
                      "last_update_spoken_en": en + (f" Officer's note: {note}" if note else ""),
                      "sla_due_at": c.sla_due_at and as_utc(c.sla_due_at).isoformat().replace("+00:00", "Z"),
                      "sla_due_spoken_hi": due_hi})
    recent = None
    ids = [c.id for c in rows]
    if ids:
        b = session.exec(select(CallBridge).where(col(CallBridge.complaint_id).in_(ids),
                                                  col(CallBridge.created_at) >= utcnow() - timedelta(hours=48),
                                                  col(CallBridge.status).not_in(("not_sent",)))
                         .order_by(col(CallBridge.created_at).desc())).first()
        if b is not None:
            officer = session.get(AppUser, b.officer_user_id)
            c = next(x for x in rows if x.id == b.complaint_id)
            recent = {"call_bridge_id": b.id, "ticket_id": c.ticket_id,
                      "officer_name": officer.name if officer else None,
                      "at": as_utc(b.created_at).isoformat().replace("+00:00", "Z")}
    spoken = (f"आपकी {len(open_)} शिकायत खुली है।" if open_ else "इस नंबर से कोई खुली शिकायत नहीं मिली।")
    return {"complaints": items, "recent_officer_call": recent, "spoken_hi": spoken,
            "found": bool(items), "simulated": True}


def _owned(session: Session, ticket_id: str | None, phone: str) -> Complaint:
    if not ticket_id:
        raise VoiceError(422, "validation_error", "ticket_id is required.", "शिकायत नंबर बताइए।",
                         {"fields": ["ticket_id"]})
    rows = session.exec(select(Complaint).where(Complaint.caller_phone_hash == phone_hash(phone))).all()
    match = [c for c in rows if _match_ticket(c, ticket_id)]
    if not match:
        raise VoiceError(404, "not_found", "No complaint with that number for this phone.",
                         "इस फ़ोन नंबर से इस नंबर की कोई शिकायत नहीं मिली।")
    return sorted(match, key=lambda c: c.created_at, reverse=True)[0]


def add_followup(session: Session, *, ticket_id: str | None, caller_phone: str | None, text: str | None,
                 provider_call_id: str | None) -> dict:
    phone = _phone(caller_phone)
    c = _owned(session, ticket_id, phone)
    if c.status in (Status.CLOSED, Status.REJECTED):
        raise VoiceError(409, "complaint_closed", f"{c.ticket_id} is {c.status.value}; file a new complaint instead.",
                         "यह शिकायत बंद हो चुकी है। आप नई शिकायत दर्ज करा सकते हैं।", {"ticket_id": c.ticket_id})
    clean = redact_sensitive((text or "").strip())[0]
    if len(clean) < 2:
        raise VoiceError(422, "validation_error", "text is required: what the caller wants to add.",
                         "आप क्या जोड़ना चाहते हैं, बताइए।", {"fields": ["text"]})
    f = CitizenFollowup(complaint_id=c.id, source="voice", provider_call_id=provider_call_id, text=clean[:2000])  # type: ignore[arg-type]
    session.add(f)
    c.updated_at = utcnow()
    session.add(c)
    followups.open_event_task(session, c, "citizen_called_again")
    session.commit()
    return {"followup_id": f.id, "ticket_id": c.ticket_id, "status": c.status.value,
            "spoken_hi": "आपकी बात शिकायत में जोड़ दी गई है और अधिकारी को याद दिलाया जाएगा।",
            "spoken_en": "Your update has been added to the complaint and the officer will be reminded.",
            "simulated": True}


# ------------------------------------------------------------------------------------------ outbound-agent tools
def _token(session: Session, raw: str | None, **kw) -> None:
    try:
        notifier.consume_action_token(session, raw, **kw)
    except notifier.ActionTokenError as exc:
        raise VoiceError(403, "invalid_action_token", f"{exc} Update the complaint in the console instead.",
                         TOKEN_EXPIRED_HI) from exc


def _complaint(session: Session, ticket_id: str | None) -> Complaint:
    c = session.exec(select(Complaint).where(Complaint.ticket_id == (ticket_id or "").strip().upper())).first()
    if c is None:
        raise VoiceError(404, "not_found", f"No complaint {ticket_id}.", TOKEN_EXPIRED_HI)
    return c


def _move(session: Session, c: Complaint, target: Status, note: str, actor: AppUser, *, visible: bool = False) -> None:
    """Officer-as-actor status change, walking through in_progress when needed."""
    path = [target] if can_transition(c.status, target) else (
        [Status.IN_PROGRESS, target] if can_transition(c.status, Status.IN_PROGRESS)
        and can_transition(Status.IN_PROGRESS, target) else [])
    if not path:
        raise VoiceError(409, "invalid_transition", f"Can't move {c.ticket_id} from {c.status.value} to {target.value}.",
                         "यह बदलाव फ़ोन से नहीं हो सकता, कृपया console पर update करें।", {"status": c.status.value})
    for s in path:
        legacy.update_status(session, c.id, s, note=note, changed_by=f"{actor.name} (voice)"[:50],  # type: ignore[arg-type]
                             actor_user_id=actor.id, actor_kind="user", citizen_visible=visible and s == target)


def officer_ack(session: Session, body: dict) -> dict:
    c = _complaint(session, body.get("ticket_id"))
    officer_id = str(body.get("officer_id") or "")
    attempt_id = str(body.get("followup_attempt_id") or "")
    _token(session, body.get("action_token"), purpose="officer_ack", object_id=attempt_id, complaint_id=c.id,
           user_id=officer_id)
    officer = session.get(AppUser, officer_id)
    if officer is None:
        raise VoiceError(403, "invalid_action_token", "Unknown officer.", TOKEN_EXPIRED_HI)
    action = (body.get("action") or "").strip().lower()
    note = redact_sensitive((body.get("note") or "").strip())[0][:500] or None
    now = utcnow()
    attempt = session.get(FollowUpAttempt, attempt_id)
    if attempt is not None:
        attempt.outcome = action
        session.add(attempt)
    msg_hi = "धन्यवाद जी, दर्ज कर दिया।"
    if action == "acknowledge":
        if c.status == Status.NEW:
            _move(session, c, Status.ACKNOWLEDGED, note or "Acknowledged by phone", officer)
    elif action == "in_progress":
        if c.status != Status.IN_PROGRESS:
            _move(session, c, Status.IN_PROGRESS, note or "Officer said work is in progress (phone)", officer)
    elif action == "resolved":
        if c.status != Status.RESOLVED:
            _move(session, c, Status.RESOLVED, note or "Officer said resolved by phone; citizen confirmation pending",
                  officer, visible=True)
        msg_hi = "धन्यवाद जी, हल हुआ दर्ज कर दिया। नागरिक से पुष्टि ली जाएगी।"
    elif action in ("need_help", "not_my_area"):
        text = ("Officer asked for help (by phone)" if action == "need_help" else "Officer says this is not their area")
        session.add(Note(complaint_id=c.id, author_user_id=officer.id, author_name=f"{officer.name} (voice)",  # type: ignore[arg-type]
                         visibility="internal", text=f"{text}: {note}" if note else text, created_at=now))
        office = session.get(Office, c.office_id) if c.office_id else None
        head = session.get(AppUser, office.head_user_id) if office and office.head_user_id else None
        if head is not None:
            notifier.send_sms(session, complaint_id=c.id, audience="officer", to_phone=user_phone(head),
                              template=f"officer_{action}", target_user_id=head.id, who=f"office head {head.name}",
                              text=f"Shikayat Saathi DEMO: {officer.name} says '{text}' for {c.ticket_id}. Please reassign or help.")
        if action == "not_my_area":
            row = session.exec(select(ComplaintAssignee).where(
                ComplaintAssignee.complaint_id == c.id, ComplaintAssignee.user_id == officer.id,
                col(ComplaintAssignee.active).is_(True))).first()
            if row is not None:
                row.active = False
                session.add(row)
            if c.primary_assignee_id == officer.id:
                c.primary_assignee_id = None
                session.add(c)
            msg_hi = "समझ गई, यह शिकायत आपके दफ़्तर के प्रमुख को वापस भेज दी है।"
        else:
            followups.snooze(session, None, c, 120, now)
            msg_hi = "ठीक है, आपके दफ़्तर के प्रमुख को मदद के लिए बता दिया है।"
    elif action == "remind_later":
        minutes = max(15, min(int(body.get("remind_after_minutes") or 120), 24 * 60))
        followups.snooze(session, None, c, minutes, now)
        msg_hi = f"ठीक है, {minutes} मिनट बाद फिर याद दिलाऊँगी।"
    else:
        raise VoiceError(422, "validation_error",
                         "action must be one of: acknowledge, in_progress, resolved, need_help, remind_later, not_my_area.",
                         "जवाब समझ नहीं आया।", {"fields": ["action"]})
    session.flush()
    session.refresh(c)
    followups.recheck_complaint(session, c, now, reason=f"officer {action} by phone")
    session.commit()
    return {"ok": True, "ticket_id": c.ticket_id, "new_status": c.status.value, "message_hi": msg_hi,
            "message_en": f"Recorded: {action}."}


def bridge_outcome(session: Session, body: dict) -> dict:
    bridge_id = str(body.get("call_bridge_id") or "")
    bridge = session.get(CallBridge, bridge_id)
    if bridge is None:
        raise VoiceError(404, "not_found", f"No call bridge {bridge_id}.", TOKEN_EXPIRED_HI)
    _token(session, body.get("action_token"), purpose="bridge_outcome", object_id=bridge.id,
           user_id=bridge.officer_user_id)
    outcome = (body.get("outcome") or "").strip().lower()
    if outcome not in ("officer_busy", "officer_declined", "wrong_officer", "connected"):
        raise VoiceError(422, "validation_error", "outcome must be officer_busy, officer_declined, wrong_officer or connected.",
                         "जवाब समझ नहीं आया।", {"fields": ["outcome"]})
    now = utcnow()
    minutes = body.get("callback_after_minutes")
    bridge.status = outcome if outcome != "connected" else "connected"
    bridge.note = redact_sensitive((body.get("note") or "").strip())[0][:500] or None
    retry_hi = None
    if minutes:
        bridge.retry_after = now + timedelta(minutes=max(5, min(int(minutes), 24 * 60)))
        retry_hi, _ = due_spoken(bridge.retry_after, now)
    session.add(bridge)
    c = session.get(Complaint, bridge.complaint_id)
    if outcome == "wrong_officer" and c is not None:
        officer = session.get(AppUser, bridge.officer_user_id)
        session.add(Note(complaint_id=c.id, author_user_id=bridge.officer_user_id,  # type: ignore[arg-type]
                         author_name=f"{officer.name if officer else 'Officer'} (voice)", visibility="internal",
                         text=f"Officer says this is not their case{': ' + bridge.note if bridge.note else ''}",
                         created_at=now))
    session.commit()
    return {"ok": True, "call_bridge_id": bridge.id, "status": bridge.status, "retry_at_spoken_hi": retry_hi,
            "message_hi": "ठीक है, नोट कर लिया।"}


def citizen_response(session: Session, body: dict) -> dict:
    c = _complaint(session, body.get("ticket_id"))
    notification_id = str(body.get("notification_id") or "")
    _token(session, body.get("action_token"), purpose="citizen_response", object_id=notification_id,
           complaint_id=c.id)
    response = (body.get("response") or "").strip().lower()
    note = redact_sensitive((body.get("note") or "").strip())[0][:1000] or None
    now = utcnow()
    row = session.get(NotificationOutbox, notification_id)
    if row is not None:
        row.outcome = "connected_and_delivered" if response != "wrong_person" else "wrong_person"
        session.add(row)
    msg_hi = "धन्यवाद, आपकी बात दर्ज कर ली है।"
    if response == "resolved":
        session.add(CitizenFollowup(complaint_id=c.id, source="voice", provider_call_id=body.get("provider_call_id"),  # type: ignore[arg-type]
                                    text="Citizen confirmed the problem is solved" + (f": {note}" if note else "")))
    elif response == "not_resolved":
        session.add(CitizenFollowup(complaint_id=c.id, source="voice", provider_call_id=body.get("provider_call_id"),  # type: ignore[arg-type]
                                    text="Citizen says NOT solved" + (f": {note}" if note else "")))
        if c.status == Status.RESOLVED:
            legacy.update_status(session, c.id, Status.IN_PROGRESS, note="Reopened: citizen says not solved (update call)",  # type: ignore[arg-type]
                                 changed_by="citizen (voice)", actor_kind="citizen", citizen_visible=True)
            session.refresh(c)
            followups.open_event_task(session, c, "reopened", now)
            msg_hi = "मैंने शिकायत दोबारा खोल दी है, अधिकारी को फिर भेजी जाएगी।"
        else:
            followups.open_event_task(session, c, "citizen_called_again", now)
    elif response == "wants_officer_call":
        session.add(CitizenFollowup(complaint_id=c.id, source="voice", provider_call_id=body.get("provider_call_id"),  # type: ignore[arg-type]
                                    text="Citizen asked the officer to call back" + (f": {note}" if note else "")))
        followups.open_event_task(session, c, "citizen_called_again", now)
        msg_hi = "मैं अधिकारी से कहूँगी कि वह आपको इसी शिकायत साथी नंबर से कॉल करें।"
    elif response == "wrong_person":
        msg_hi = "माफ़ कीजिए, शायद गलत नंबर लग गया।"
    else:
        raise VoiceError(422, "validation_error",
                         "response must be resolved, not_resolved, wants_officer_call or wrong_person.",
                         "जवाब समझ नहीं आया।", {"fields": ["response"]})
    session.commit()
    session.refresh(c)
    return {"ok": True, "ticket_id": c.ticket_id, "new_status": c.status.value, "message_hi": msg_hi}


def connect_officer(session: Session, body: dict) -> dict:
    phone = _phone(body.get("caller_phone"))
    bridge = session.get(CallBridge, str(body.get("call_bridge_id") or ""))
    c = session.get(Complaint, bridge.complaint_id) if bridge else None
    if bridge is None or c is None or c.caller_phone_hash != phone_hash(phone):
        raise VoiceError(404, "not_found", "No recent officer call for this phone.",
                         "इस नंबर पर हाल में किसी अधिकारी की कॉल नहीं मिली।")
    officer = session.get(AppUser, bridge.officer_user_id)
    if officer is None:
        raise VoiceError(404, "not_found", "The officer for that call no longer exists.", TRY_AGAIN_HI)
    try:
        new = masked_call.start_bridge(session, officer, c, reason="Citizen called back", direction="citizen_callback")
    except masked_call.CallCheckError as exc:
        new = None
        log.info("connect_officer for %s not started: %s", c.ticket_id, exc.message)
    if new is not None and new.status == "dialing_officer":
        return {"status": "requested", "call_bridge_id": new.id,
                "eta_spoken_hi": f"{officer.name} जी आपको 10 मिनट में इसी शिकायत साथी नंबर से कॉल करेंगे।"}
    session.add(CitizenFollowup(complaint_id=c.id, source="voice", provider_call_id=body.get("provider_call_id"),  # type: ignore[arg-type]
                                text="Citizen called back and asked to speak to the officer"))
    followups.open_event_task(session, c, "citizen_called_again")
    session.commit()
    return {"status": "message_taken", "call_bridge_id": None,
            "eta_spoken_hi": "आपका संदेश दर्ज कर लिया है; अधिकारी को console पर दिखेगा और वे आपसे संपर्क करेंगे।"}
