"""Voice platform outbound calling client: POST {VOICE_API_BASE}/calling/outbound/individual with X-API-KEY.

Three agents use the same call with a different agent_id: Officer Connect (masked call), Officer Follow-up
(overdue reminder) and Citizen Update. Phone numbers passed here are never logged.
"""

import logging
from dataclasses import dataclass
from typing import Any

import httpx

from app.config import Settings, get_settings

log = logging.getLogger(__name__)

AGENT_SETTING = {
    "officer_connect": "voice_officer_connect_agent_id",
    "officer_followup": "voice_officer_followup_agent_id",
    "citizen_update": "voice_citizen_update_agent_id",
}


class VoiceProviderNotConfiguredError(Exception):
    def __init__(self, missing: list[str]):
        self.missing = missing
        super().__init__(
            "Voice calling not configured: set " + ", ".join(missing)
            + " in backend/.env and restart. Nothing was dialled."
        )


class VoiceProviderCallError(Exception):
    """The voice platform refused the call or did not answer."""


@dataclass
class VoiceProviderCallResult:
    call_id: str | None
    raw: dict[str, Any]


def make_http_client(settings: Settings) -> httpx.Client:
    """Separate factory so tests can swap in httpx.MockTransport."""
    return httpx.Client(timeout=settings.voice_timeout_seconds)


def missing_settings(kind: str, settings: Settings | None = None) -> list[str]:
    s = settings or get_settings()
    missing = []
    if not s.voice_api_base:
        missing.append("VOICE_API_BASE")
    if not s.voice_api_key:
        missing.append("VOICE_API_KEY")
    if not s.voice_from_number:
        missing.append("VOICE_FROM_NUMBER")
    if not getattr(s, AGENT_SETTING[kind]):
        missing.append(AGENT_SETTING[kind].upper())
    return missing


def _call_id(body: dict[str, Any]) -> str | None:
    for container in (body, body.get("data") if isinstance(body.get("data"), dict) else None):
        if not container:
            continue
        for key in ("call_id", "callId", "id"):
            if container.get(key):
                return str(container[key])
    return None


def place_call(kind: str, *, name: str, mobile_number: str, custom_args: dict[str, Any],
               settings: Settings | None = None) -> VoiceProviderCallResult:
    s = settings or get_settings()
    missing = missing_settings(kind, s)
    if missing:
        raise VoiceProviderNotConfiguredError(missing)
    body: dict[str, Any] = {
        "name": name,
        "mobile_number": mobile_number,
        "agent_id": getattr(s, AGENT_SETTING[kind]),
        "from_number": s.voice_from_number,
        "custom_args_values": custom_args,
    }
    if s.public_api_base:
        body["callback_url"] = s.public_api_base.rstrip("/") + "/api/v2/webhooks/voice/call-events"
    url = s.voice_api_base.rstrip("/") + "/calling/outbound/individual"
    try:
        with make_http_client(s) as client:
            res = client.post(url, json=body, headers={"X-API-KEY": s.voice_api_key or ""})
    except httpx.TimeoutException as exc:
        log.warning("Voice outbound %s timed out (kind=%s)", url, kind, exc_info=True)
        raise VoiceProviderCallError("The voice platform didn't respond in time. Try again in a minute.") from exc
    except httpx.HTTPError as exc:
        log.warning("Voice outbound %s failed (kind=%s)", url, kind, exc_info=True)
        raise VoiceProviderCallError(f"Couldn't reach the voice platform: {type(exc).__name__}. "
                             "Check VOICE_API_BASE and the network, then try again.") from exc
    if res.status_code >= 400:
        snippet = res.text[:200]
        log.warning("Voice outbound refused kind=%s status=%s body=%s", kind, res.status_code, snippet)
        raise VoiceProviderCallError(f"The voice platform refused the call (HTTP {res.status_code}). "
                             "Check VOICE_API_KEY, agent id and from-number.")
    try:
        data = res.json()
    except ValueError:
        data = {}
    if not isinstance(data, dict):
        data = {"response": data}
    call_id = _call_id(data)
    log.info("Voice outbound accepted kind=%s call_id=%s", kind, call_id)
    return VoiceProviderCallResult(call_id=call_id, raw=data)
