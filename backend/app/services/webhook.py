"""Voice platform post-call webhook (`all_processing_completed`) → call_record + bridge / follow-up / notification updates.

Before anything is stored: `citizen_number` and `action_token` are deleted everywhere in the payload, phone
numbers are replaced by their hash, and every string is redacted (OTP / PIN / card / Aadhaar). Idempotent on
(call_id, event).
"""

import json
import logging
import re
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.console_models import CallBridge, CallRecord, FollowUpAttempt, NotificationOutbox
from app.domain import utcnow
from app.engine.safety import REDACTED, redact_sensitive
from app.models import Complaint
from app.phone import PhoneFormatError, phone_hash

log = logging.getLogger(__name__)

DROP_KEYS = {"citizen_number", "action_token"}
PHONE_KEYS = {"from_number", "to_number", "mobile_number", "caller_phone", "phone"}
_AADHAAR = re.compile(r"(?i)((?:aadhaa?r|आधार)\D{0,20}?)(\d[\d\s-]{10,14}\d)|(?<!\d)(\d{4}[ -]\d{4}[ -]\d{4})(?!\d)")
_NO_ANSWER = ("no_answer", "not_answered", "unanswered", "busy", "no-answer", "missed", "rejected", "not_connected")


class WebhookPayloadError(ValueError):
    pass


def redact_text(text: str, secrets: list[str]) -> str:
    out = redact_sensitive(text)[0]
    out = _AADHAAR.sub(lambda m: (m.group(1) + REDACTED) if m.group(1) else REDACTED, out)
    for s in secrets:
        if s and len(s) >= 6:
            out = out.replace(s, REDACTED)
            digits = s.lstrip("+")
            out = out.replace(digits[-10:], REDACTED) if len(digits) >= 10 else out
    return out


def sanitize(value: Any, secrets: list[str]) -> Any:
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            if k in DROP_KEYS:
                continue
            if k in PHONE_KEYS and isinstance(v, str) and v:
                try:
                    out[k + "_hash"] = phone_hash(v)
                except PhoneFormatError:
                    out[k + "_hash"] = None
                continue
            out[k] = sanitize(v, secrets)
        return out
    if isinstance(value, list):
        return [sanitize(v, secrets) for v in value]
    if isinstance(value, str):
        return redact_text(value, secrets)
    return value


def _maybe_json(v: Any) -> Any:
    if isinstance(v, str) and v.strip()[:1] in ("{", "["):
        try:
            return json.loads(v)
        except json.JSONDecodeError:
            return v
    return v


def _collect_secrets(value: Any, out: list[str]) -> None:
    if isinstance(value, dict):
        for k, v in value.items():
            if k in DROP_KEYS and isinstance(v, str):
                out.append(v)
            else:
                _collect_secrets(_maybe_json(v), out)
    elif isinstance(value, list):
        for v in value:
            _collect_secrets(v, out)


def _int(v: Any) -> int | None:
    try:
        return int(float(v)) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _no_answer(status: str | None, sub: str | None) -> bool:
    text = f"{status or ''} {sub or ''}".lower()
    return any(k in text for k in _NO_ANSWER)


def process(session: Session, payload: dict[str, Any]) -> dict[str, Any]:
    call_id = str(payload.get("call_id") or payload.get("id") or "").strip()
    if not call_id:
        raise WebhookPayloadError("call_id is missing from the webhook body; the voice platform must send call_id.")
    event = str(payload.get("event") or payload.get("event_type") or "all_processing_completed")[:60]
    if session.exec(select(CallRecord).where(CallRecord.provider_call_id == call_id, CallRecord.event == event)).first():
        return {"accepted": True, "duplicate": True, "call_id": call_id}

    secrets: list[str] = []
    _collect_secrets(payload, secrets)
    custom = _maybe_json(payload.get("custom_args_values")) or {}
    if not isinstance(custom, dict):
        custom = {}
    clean = sanitize({**payload, "custom_args_values": custom,
                      "tool_call_logs": _maybe_json(payload.get("tool_call_logs"))}, secrets)
    status = (str(payload.get("status")) if payload.get("status") is not None else None)
    sub = (str(payload.get("sub_status")) if payload.get("sub_status") is not None else None)
    duration = _int(payload.get("call_duration") or payload.get("duration"))
    transcript = sanitize(_maybe_json(payload.get("transcript")), secrets)
    now = utcnow()

    kind, complaint_ids = "inbound", []
    if custom.get("call_bridge_id"):
        kind = "bridge"
        bridge = session.get(CallBridge, str(custom["call_bridge_id"]))
        if bridge is not None:
            complaint_ids = [bridge.complaint_id]
            if bridge.status in ("requested", "dialing_officer", "dialing_citizen", "connected", "failed"):
                if _no_answer(status, sub):
                    bridge.status = "citizen_no_answer" if "citizen" in (sub or "").lower() or "transfer" in (sub or "").lower() \
                        else "officer_no_answer"
                elif duration and duration > 0:
                    bridge.status = "completed"
                else:
                    bridge.status = "failed"
                    bridge.failure_reason = f"Call ended with status {status or 'unknown'} {sub or ''}".strip()
            bridge.duration_s, bridge.ended_at = duration, now
            bridge.provider_bridge_id = bridge.provider_bridge_id or call_id
            session.add(bridge)
    elif custom.get("followup_attempt_id"):
        kind = "officer_followup"
        att = session.get(FollowUpAttempt, str(custom["followup_attempt_id"]))
        if att is not None:
            complaint_ids = [att.complaint_id]
            if att.outcome is None:
                att.outcome = "no_answer" if _no_answer(status, sub) or not duration else "answered"
            att.provider_call_id = att.provider_call_id or call_id
            session.add(att)
    elif custom.get("notification_id"):
        kind = "citizen_update"
        row = session.get(NotificationOutbox, str(custom["notification_id"]))
        if row is not None:
            complaint_ids = [row.complaint_id] if row.complaint_id else []
            if row.outcome is None:
                row.outcome = "no_answer" if _no_answer(status, sub) or not duration else "connected"
            row.provider_call_id = row.provider_call_id or call_id
            session.add(row)
    else:
        complaint_ids = [c.id for c in session.exec(select(Complaint).where(Complaint.provider_call_id == call_id)).all()]

    from_hash = None
    if isinstance(payload.get("from_number"), str):
        try:
            from_hash = phone_hash(payload["from_number"])
        except PhoneFormatError:
            from_hash = None
    rec = CallRecord(provider_call_id=call_id, event=event, kind=kind,
                     complaint_id=complaint_ids[0] if complaint_ids else None,
                     direction="inbound" if kind == "inbound" else "outbound", status=status and status[:40],
                     sub_status=sub and sub[:80], from_hash=from_hash, duration_s=duration,
                     transcript_redacted=transcript,
                     recording_url=(str(payload["recording_url"])[:600] if payload.get("recording_url") else None),
                     raw_webhook_redacted=clean, received_at=now)
    session.add(rec)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()  # the same event raced in on another worker
        return {"accepted": True, "duplicate": True, "call_id": call_id}
    log.info("Voice webhook call_id=%s event=%s kind=%s complaints=%s", call_id, event, kind, complaint_ids)
    return {"accepted": True, "duplicate": False, "call_id": call_id, "kind": kind,
            "attached_complaints": len(complaint_ids)}
