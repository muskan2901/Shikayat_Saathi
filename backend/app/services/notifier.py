"""Notifications: SMS (log-only sender) and outbound voice calls, all recorded in notification_outbox.

Never a silent no-op and never a fake success:
- SMS: there is no SMS provider. The text is recorded with status "logged_not_sent".
- Voice: if the voice platform is not configured the row is "not_sent" with the reason; a voice platform error is "failed";
  only an accepted voice platform request is "sent".
The outbox never stores a phone number (hash + last 4 only) or an action token.
"""

import hashlib
import logging
import secrets
from datetime import datetime, timedelta
from typing import Any, Protocol

from sqlmodel import Session

from app.console_models import ActionToken, NotificationOutbox
from app.domain import as_utc, utcnow
from app.phone import phone_hash
from app.services import voice_provider

log = logging.getLogger(__name__)

SECRET_ARG_KEYS = ("citizen_number", "action_token")


class SmsSender(Protocol):
    def send(self, to_phone: str, text: str) -> tuple[str, str | None]:
        """Returns (status, note)."""


class LogSmsSender:
    """Records the SMS text in the outbox only. Clearly labelled: nothing leaves the server."""

    def send(self, to_phone: str, text: str) -> tuple[str, str | None]:
        return "logged_not_sent", "No SMS provider is connected in this demo: the text was recorded, not sent."


sms_sender: SmsSender = LogSmsSender()


def send_sms(session: Session, *, complaint_id: int | None, audience: str, to_phone: str | None, template: str,
             text: str, target_user_id: str | None = None, who: str = "the recipient") -> NotificationOutbox:
    row = NotificationOutbox(complaint_id=complaint_id, audience=audience, target_user_id=target_user_id,
                             channel="sms", template=template, text=text[:1000], status="not_sent")
    if not to_phone:
        row.last_error = f"SMS not sent: no phone number on file for {who}."
    else:
        row.to_phone_hash, row.to_phone_last4 = phone_hash(to_phone), to_phone[-4:]
        row.status, row.last_error = sms_sender.send(to_phone, text)
    session.add(row)
    session.flush()
    return row


def place_voice(session: Session, *, kind: str, complaint_id: int | None, audience: str, to_phone: str | None,
                name: str, custom_args: dict[str, Any], template: str, text: str | None = None,
                target_user_id: str | None = None, who: str = "the recipient",
                outbox_id: str | None = None) -> NotificationOutbox:
    """One outbound voice call (officer_connect | officer_followup | citizen_update), recorded in the outbox."""
    safe_args = {k: v for k, v in custom_args.items() if k not in SECRET_ARG_KEYS}
    row = NotificationOutbox(complaint_id=complaint_id, audience=audience, target_user_id=target_user_id,
                             channel=kind, template=template, text=text, payload=safe_args, status="not_sent")
    if outbox_id:
        row.id = outbox_id
    if not to_phone:
        row.last_error = f"Call not placed: no phone number on file for {who}."
    else:
        row.to_phone_hash, row.to_phone_last4 = phone_hash(to_phone), to_phone[-4:]
        try:
            result = voice_provider.place_call(kind, name=name, mobile_number=to_phone, custom_args=custom_args)
        except voice_provider.VoiceProviderNotConfiguredError as exc:
            row.status, row.last_error = "not_sent", str(exc)
        except voice_provider.VoiceProviderCallError as exc:
            row.status, row.last_error = "failed", str(exc)
        else:
            row.status, row.provider_call_id, row.sent_at = "sent", result.call_id, utcnow()
    if row.status != "sent":
        log.info("Outbound %s for complaint %s recorded as %s: %s", kind, complaint_id, row.status, row.last_error)
    session.add(row)
    session.flush()
    return row


# ------------------------------------------------------------------------------------------ action tokens
def _hash(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def new_action_token(session: Session, *, purpose: str, complaint_id: int, object_id: str,
                     user_id: str | None = None, hours: int = 2, now: datetime | None = None) -> str:
    raw = secrets.token_urlsafe(24)
    now = now or utcnow()
    session.add(ActionToken(token_hash=_hash(raw), purpose=purpose, complaint_id=complaint_id, user_id=user_id,
                            object_id=object_id, expires_at=now + timedelta(hours=hours), created_at=now))
    return raw


class ActionTokenError(Exception):
    pass


def consume_action_token(session: Session, raw: str | None, *, purpose: str, object_id: str,
                         complaint_id: int | None = None, user_id: str | None = None) -> ActionToken:
    """Single use, bound to purpose + object (+ complaint, user). Raises ActionTokenError; does not commit."""
    if not raw:
        raise ActionTokenError("action_token is missing.")
    tok = session.get(ActionToken, _hash(raw))
    if tok is None or tok.purpose != purpose or tok.object_id != object_id:
        raise ActionTokenError("This action token is not valid for this request.")
    if complaint_id is not None and tok.complaint_id != complaint_id:
        raise ActionTokenError("This action token belongs to a different complaint.")
    if user_id is not None and tok.user_id != user_id:
        raise ActionTokenError("This action token belongs to a different officer.")
    if tok.used_at is not None:
        raise ActionTokenError("This action token was already used.")
    if as_utc(tok.expires_at) <= utcnow():
        raise ActionTokenError("This action token has expired.")
    tok.used_at = utcnow()
    session.add(tok)
    return tok
