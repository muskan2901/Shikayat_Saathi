"""Pull finished voice-platform calls (transcript, recording, analysis) into Shikayat.

The push path is the voice platform's event subscription (all_processing_completed → /api/v2/webhooks/voice/call-events),
which needs a public URL. This pull path needs nothing public: it lists the Shikayat agents' recent calls via
the voice platform's API, fetches each finished call's details, reshapes them into the webhook body, and hands them to the
same webhook.process(), so both paths store exactly the same thing and dedupe against each other
(CallRecord is unique per (provider_call_id, event)).
"""

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

import httpx
from sqlmodel import Session, select

from app.config import Settings, get_settings
from app.console_models import CallRecord
from app.domain import IST, utcnow
from app.services import webhook
from app.services.voice_provider import make_http_client

log = logging.getLogger(__name__)

EVENT = "all_processing_completed"  # same event name the push webhook uses, so the two paths dedupe
FINISHED = {"completed", "failed", "no-answer", "no_answer", "busy", "cancelled", "not_connected", "voicemail"}
AGENT_SETTINGS = ("voice_citizen_line_agent_id", "voice_officer_connect_agent_id",
                  "voice_officer_followup_agent_id", "voice_citizen_update_agent_id")


class CallSyncNotConfigured(Exception):
    pass


@dataclass
class SyncResult:
    agents: int = 0
    listed: int = 0
    imported: int = 0
    already_had: int = 0
    not_ready: int = 0
    errors: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return self.__dict__ | {"errors": self.errors[:20]}


def _agent_ids(s: Settings) -> list[str]:
    return [v for v in (getattr(s, k) for k in AGENT_SETTINGS) if v]


def _parse_time(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


def _transcript(details: dict[str, Any], client: httpx.Client) -> Any:
    """The voice platform puts the transcript in `transcription_url`: usually inline JSON turns, sometimes a real URL."""
    raw = details.get("transcript") or details.get("transcription_url")
    if isinstance(raw, list):
        return raw
    if not isinstance(raw, str) or not raw.strip():
        return None
    text = raw.strip()
    if text.startswith(("http://", "https://")):
        res = client.get(text)
        res.raise_for_status()
        text = res.text
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text  # plain-text transcript: stored as is


def to_webhook_body(details: dict[str, Any], transcript: Any) -> dict[str, Any]:
    """Reshape GET /calling/call-details into the all_processing_completed webhook body."""
    return {
        "event": EVENT,
        "call_id": details.get("id"),
        "call_sid": details.get("call_sid"),
        "status": details.get("status") or details.get("call_status"),
        "sub_status": details.get("call_sub_status"),
        "call_type": details.get("call_direction"),
        "call_duration": details.get("call_duration"),
        "transcript": transcript,
        "recording_url": details.get("recording_url"),
        "platform_analysis": details.get("platform_analysis"),
        "client_analysis": details.get("client_analysis"),
        "from_number": details.get("from_number"),
        "to_number": details.get("to_number"),
        "custom_args_values": details.get("custom_args_values") or {},
        "agent_id": details.get("agent_id"),
        "initiation_time": details.get("initiation_time"),
        "source": "call_sync",
    }


def _get(client: httpx.Client, s: Settings, path: str, params: dict[str, Any]) -> Any:
    res = client.get(f"{s.voice_api_base.rstrip('/')}{path}", params=params, headers={"X-API-KEY": s.voice_api_key or ""})
    res.raise_for_status()
    body = res.json()
    return body.get("data", body) if isinstance(body, dict) else body


def sync(session: Session, settings: Settings | None = None, *, lookback_days: int | None = None) -> SyncResult:
    s = settings or get_settings()
    agents = _agent_ids(s)
    if not s.voice_api_base or not s.voice_api_key or not agents:
        raise CallSyncNotConfigured("Call sync is not configured: set VOICE_API_BASE, VOICE_API_KEY and at least one "
                                    "agent id (VOICE_CITIZEN_LINE_AGENT_ID, …) in backend/.env, then retry.")
    result = SyncResult(agents=len(agents))
    now = utcnow()
    today_ist = now.astimezone(IST).date()
    # The voice platform's history filter ignores start_date unless end_date is also sent (returns no calls).
    start = (today_ist - timedelta(days=lookback_days or s.call_sync_lookback_days)).isoformat()
    end = (today_ist + timedelta(days=1)).isoformat()
    ready_before = now - timedelta(minutes=s.call_sync_min_age_minutes)
    with make_http_client(s) as client:
        for agent_id in agents:
            offset = 0
            while True:
                try:
                    page = _get(client, s, "/calling/history/v2",
                                {"agent_id": agent_id, "start_date": start, "end_date": end,
                                 "limit": 100, "offset": offset})
                except (httpx.HTTPError, ValueError) as exc:
                    result.errors.append(f"Couldn't list calls for agent {agent_id}: {exc}")
                    log.warning("Call sync: listing calls for agent %s failed", agent_id, exc_info=True)
                    break
                calls = (page or {}).get("calls") or []
                result.listed += len(calls)
                for call in calls:
                    _import_one(session, s, client, call, ready_before, result)
                if len(calls) < 100:
                    break
                offset += 100
    log.info("Call sync: %s", result.as_dict())
    return result


def _import_one(session: Session, s: Settings, client: httpx.Client, call: dict[str, Any],
                ready_before: datetime, result: SyncResult) -> None:
    call_id = str(call.get("id") or "")
    if not call_id:
        return
    if session.exec(select(CallRecord).where(CallRecord.provider_call_id == call_id, CallRecord.event == EVENT)).first():
        result.already_had += 1
        return
    started = _parse_time(call.get("initiation_time") or call.get("created_at"))
    status = str(call.get("status") or call.get("call_status") or "").lower()
    if status not in FINISHED or (started and started > ready_before):
        result.not_ready += 1
        return
    try:
        details = _get(client, s, "/calling/call-details", {"id": call_id, "send_analysis": "true"})
        body = to_webhook_body(details, _transcript(details, client))
        webhook.process(session, body)
        result.imported += 1
    except (httpx.HTTPError, ValueError) as exc:
        result.errors.append(f"Couldn't fetch call {call_id} from the voice platform: {exc}")
        log.warning("Call sync: fetching call %s failed", call_id, exc_info=True)
    except webhook.WebhookPayloadError as exc:
        result.errors.append(f"Call {call_id} could not be stored: {exc}")
        log.warning("Call sync: call %s rejected by the webhook handler: %s", call_id, exc)
